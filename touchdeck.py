#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TouchDeck – ein Stream-Deck-artiger Starter für den Raspberry Pi mit Touchscreen.

Jeder Button kann
  • eine Weboberfläche direkt in der App öffnen (Portainer, Proxmox, NAS …),
  • ein Programm auf dem Pi starten (Terminal, Dateimanager …),
  • einen Befehl ausführen (Container starten/stoppen, Neustart …).

Buttons zeigen echte Bilder: Logos aus der Sammlung „dashboard-icons“,
die Symbole der installierten Programme oder eigene Bilder.

Bedienung:
  • Button antippen            → ausführen
  • Button lange drücken       → bearbeiten
  • „✎ Bearbeiten“ oben rechts → Bearbeiten-Modus (Buttons hinzufügen, ändern,
                                 verschieben, löschen, App beenden)

Fenster/Vollbild: Knopf „⛶“ oben rechts (oder F11)

Konfiguration: ~/.config/touchdeck/config.json
Eigene Bilder: ~/.config/touchdeck/icons/
Testen am PC:  python3 touchdeck.py --windowed
"""

import base64
import glob
import math
import hashlib
import hmac
import ipaddress
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlencode, urlparse

__version__ = "4.2.0"

# Touch-Gesten (Wischen/Zoomen) in Webseiten erlauben
_flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
if "--touch-events" not in _flags:
    _flags += " --touch-events=enabled"
if hasattr(os, "geteuid") and os.geteuid() == 0 and "--no-sandbox" not in _flags:
    _flags += " --no-sandbox"  # Chromium startet als root nur ohne Sandbox
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = _flags.strip()

try:
    from PyQt6.QtCore import (Qt, QUrl, QTimer, QProcess, QProcessEnvironment, QObject, QRect,
                              QSize, QStandardPaths, QEvent, QCoreApplication, QPoint,
                              QPropertyAnimation, QVariantAnimation, QEasingCurve, pyqtSignal, QPointF, QRectF)
    from PyQt6.QtGui import (QColor, QIcon, QPixmap, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPen, QBrush,
                             QLinearGradient, QRadialGradient, QFont, QFontMetrics, QRegion)
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QStackedWidget, QVBoxLayout,
        QHBoxLayout, QGridLayout, QPushButton, QLabel, QLineEdit, QFrame,
        QSizePolicy, QCheckBox, QButtonGroup, QScrollArea, QScroller, QToolButton,
        QSlider, QProgressBar, QAbstractButton, QGraphicsOpacityEffect,
    )
    from PyQt6.QtNetwork import (QNetworkAccessManager, QNetworkRequest, QNetworkReply, QTcpSocket,
                                 QTcpServer, QHostAddress)
    try:
        from PyQt6 import sip
    except ImportError:
        import sip
    QT6 = True
except ImportError:
    try:
        from PyQt5.QtCore import (Qt, QUrl, QTimer, QProcess, QProcessEnvironment, QObject, QRect,
                                  QSize, QStandardPaths, QEvent, QCoreApplication, QPoint,
                                  QPropertyAnimation, QVariantAnimation, QEasingCurve, pyqtSignal, QPointF, QRectF)
        from PyQt5.QtGui import (QColor, QIcon, QPixmap, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPen, QBrush,
                                 QLinearGradient, QRadialGradient, QFont, QFontMetrics, QRegion)
        from PyQt5.QtWidgets import (
            QApplication, QMainWindow, QWidget, QStackedWidget, QVBoxLayout,
            QHBoxLayout, QGridLayout, QPushButton, QLabel, QLineEdit, QFrame,
            QSizePolicy, QCheckBox, QButtonGroup, QScrollArea, QScroller, QToolButton,
            QSlider, QProgressBar, QAbstractButton, QGraphicsOpacityEffect,
        )
        from PyQt5.QtNetwork import (QNetworkAccessManager, QNetworkRequest, QNetworkReply, QTcpSocket,
                                     QTcpServer, QHostAddress)
        try:
            from PyQt5 import sip
        except ImportError:
            import sip
        QT6 = False
    except ImportError:
        sys.stderr.write(
            "TouchDeck braucht PyQt.\n"
            "Installieren mit:  sudo apt install python3-pyqt6.qtwebengine\n"
            "         oder:     sudo apt install python3-pyqt5.qtwebengine\n"
        )
        sys.exit(1)


# ---------------------------------------------------------------------------
# Kleine Helfer, damit der Code mit PyQt5 und PyQt6 läuft
# ---------------------------------------------------------------------------

def safe_int(value, default=0):
    """Zahl aus fremden Daten – Unsinn wird zu default statt zu einem Absturz."""
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return default


def alive(obj):
    """True, solange das Qt-Objekt hinter dem Python-Objekt noch existiert."""
    try:
        return obj is not None and not sip.isdeleted(obj)
    except (TypeError, RuntimeError):
        return False


def _enum(owner, scope, name):
    group = getattr(owner, scope, None)
    if group is not None and hasattr(group, name):
        return getattr(group, name)
    return getattr(owner, name)


def _ival(x):
    return getattr(x, "value", x)


ALIGN_CENTER = _enum(Qt, "AlignmentFlag", "AlignCenter")
ALIGN_TOP_LEFT = _enum(Qt, "AlignmentFlag", "AlignTop") | _enum(Qt, "AlignmentFlag", "AlignLeft")
NO_FOCUS = _enum(Qt, "FocusPolicy", "NoFocus")
WA_MOUSE_TRANSPARENT = _enum(Qt, "WidgetAttribute", "WA_TransparentForMouseEvents")
WA_STYLED_BG = _enum(Qt, "WidgetAttribute", "WA_StyledBackground")
BLANK_CURSOR = _enum(Qt, "CursorShape", "BlankCursor")
KEY_ESCAPE = _enum(Qt, "Key", "Key_Escape")
KEY_Q = _enum(Qt, "Key", "Key_Q")
KEY_F11 = _enum(Qt, "Key", "Key_F11")
KEY_BACKSPACE = _enum(Qt, "Key", "Key_Backspace")
KEY_RETURN = _enum(Qt, "Key", "Key_Return")
NO_MODIFIER = _enum(Qt, "KeyboardModifier", "NoModifier")
EV_KEY_PRESS = _enum(QEvent, "Type", "KeyPress")
EV_KEY_RELEASE = _enum(QEvent, "Type", "KeyRelease")
LEFT_BUTTON = _enum(Qt, "MouseButton", "LeftButton")
ANTIALIAS = _enum(QPainter, "RenderHint", "Antialiasing")
SMOOTH_PIXMAP = _enum(QPainter, "RenderHint", "SmoothPixmapTransform")
WA_OPAQUE_PAINT = _enum(Qt, "WidgetAttribute", "WA_OpaquePaintEvent")
PRECISE_TIMER = _enum(Qt, "TimerType", "PreciseTimer")
DRAW_CHILDREN = _enum(QWidget, "RenderFlag", "DrawChildren")
TRANSPARENT = _enum(Qt, "GlobalColor", "transparent")
WINDOW_BG = "#0f172a"          # Hintergrund des Hauptfensters (siehe APP_STYLE)
LAST_INPUT = [0.0]             # Zeitpunkt der letzten Berührung (für Arbeit im Leerlauf)
UI_READY = [False]             # erst nach der Startanimation wird im Leerlauf vorbereitet
SMOOTH_UI = [True]             # flüssige Übergänge mit Bildern ("smooth_transitions" in der Konfiguration)


def _global_pos(event):
    if hasattr(event, "globalPosition"):
        return event.globalPosition().toPoint()
    return event.globalPos()


def _local_pos(event):
    if hasattr(event, "position"):
        return event.position().toPoint()
    return event.pos()
CTRL_MOD = _enum(Qt, "KeyboardModifier", "ControlModifier")
AA_SHARE_GL = _enum(Qt, "ApplicationAttribute", "AA_ShareOpenGLContexts")
PLAIN_TEXT = _enum(Qt, "TextFormat", "PlainText")
SCROLLBAR_OFF = _enum(Qt, "ScrollBarPolicy", "ScrollBarAlwaysOff")
TEXT_UNDER_ICON = _enum(Qt, "ToolButtonStyle", "ToolButtonTextUnderIcon")
TEXT_ONLY = _enum(Qt, "ToolButtonStyle", "ToolButtonTextOnly")
ELIDE_RIGHT = _enum(Qt, "TextElideMode", "ElideRight")
EXPANDING = _enum(QSizePolicy, "Policy", "Expanding")
IGNORED = _enum(QSizePolicy, "Policy", "Ignored")
UNCONNECTED = _enum(QTcpSocket, "SocketState", "UnconnectedState")


def ignore_width(*widgets):
    """Breite kommt nur noch vom Layout, nicht vom Inhalt: Wechselnde Zahlen lösen dann kein
    Neuanordnen der ganzen Seite mehr aus (spart auf dem Pi viel Zeichenarbeit)."""
    for w in widgets:
        sp = w.sizePolicy()
        sp.setHorizontalPolicy(IGNORED)
        w.setSizePolicy(sp)


def reserve_width(label, sample):
    """Feste Mindestbreite für Text, der sich ständig ändert (Uhrzeit, Sekunden)."""
    label.ensurePolished()
    label.setMinimumWidth(QFontMetrics(label.font()).horizontalAdvance(sample) + 2)


# ---------------------------------------------------------------------------
# Flüssige Übergänge
# Statt bei jedem Bild der Animation ganze Seiten neu aufzubauen und zu zeichnen (auf dem Pi
# 15–30 ms pro Bild), werden die beteiligten Seiten einmal als Bild festgehalten. Während des
# Übergangs werden nur diese Bilder verschoben – das kostet fast nichts.
# ---------------------------------------------------------------------------

def _logical_size(pm):
    dpr = pm.devicePixelRatio() or 1.0
    return QSize(int(round(pm.width() / dpr)), int(round(pm.height() / dpr)))


WEB_SHOTS = {}                     # id(Browser) → zuletzt gesehenes Bild (für Seitenübergänge)


def web_stand_in(view, live=False):
    """Ersatz für eine Browser-Fläche in Übergangsbildern. Ihr Inhalt liegt auf der Grafikkarte
    und wäre beim Abbilden oft leer oder veraltet. Ist der Browser gerade zu sehen (live), wird er
    einmal abfotografiert; sonst kommt das zuletzt gesehene Bild oder die Hintergrundfarbe der Seite."""
    key = id(view)
    if live and view.isVisible():
        try:
            pm = view.grab()
        except Exception:  # noqa: BLE001
            log_error("Browser-Bild")
            pm = None
        if snapshot_ok(pm):
            if key not in WEB_SHOTS:
                view.destroyed.connect(lambda _obj=None, k=key: WEB_SHOTS.pop(k, None))
            WEB_SHOTS[key] = pm
            return pm
    pm = WEB_SHOTS.get(key)
    if pm is not None and _logical_size(pm) == view.size():
        return pm
    try:
        color = QColor(view.page().backgroundColor())
        if color.isValid() and color.alpha() > 0:
            return color
    except Exception:  # noqa: BLE001
        pass
    return QColor("white")


def render_widget(widget, fill=None, size=None, live=False):
    """Bild eines Widgets mit allen Kindern. fill = Farbe darunter (None = durchsichtig).
    Anders als grab() malt das nicht den grauen Standard-Hintergrund unter durchsichtige Seiten.
    Browser-Flächen werden nicht mit abgebildet, sondern durch web_stand_in() ersetzt; Knöpfe mit
    der Eigenschaft "td_float" (schweben über dem Browser) kommen danach obendrauf."""
    size = size or widget.size()
    try:
        dpr = float(widget.devicePixelRatioF())
    except AttributeError:
        dpr = 1.0
    pm = QPixmap(max(1, int(size.width() * dpr)), max(1, int(size.height() * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(QColor(fill) if fill else TRANSPARENT)
    layout = widget.layout()
    if layout is not None:
        layout.activate()                 # noch nie gezeigte Seiten erst richtig anordnen
    holes = []
    if _WE is not None:                   # Browser-Teil geladen: gibt es sichtbare Browser?
        for view in widget.findChildren(_WE[0]):
            if view.isVisibleTo(widget) and not view.size().isEmpty():
                rect = QRect(view.mapTo(widget, QPoint(0, 0)), view.size())
                holes.append((rect, web_stand_in(view, live)))
    p = QPainter(pm)
    if not holes:
        widget.render(p, QPoint(), QRegion(), DRAW_CHILDREN)
    else:
        region = QRegion(QRect(QPoint(0, 0), size))
        for rect, _stand_in in holes:
            region = region.subtracted(QRegion(rect))
        widget.render(p, QPoint(), region, DRAW_CHILDREN)
        for rect, stand_in in holes:
            if isinstance(stand_in, QPixmap):
                p.drawPixmap(rect, stand_in)
            else:
                p.fillRect(rect, stand_in)
        for child in widget.findChildren(QWidget):
            if child.property("td_float") and child.isVisibleTo(widget):
                child.render(p, child.mapTo(widget, QPoint(0, 0)), QRegion(), DRAW_CHILDREN)
    p.end()
    return pm


def window_area(widget, rect):
    """Was im Fenster gerade unter rect (in Koordinaten von widget) zu sehen ist."""
    win = widget.window()
    top_left = widget.mapTo(win, rect.topLeft())
    area = QRect(top_left, rect.size())
    try:
        dpr = float(win.devicePixelRatioF())
    except AttributeError:
        dpr = 1.0
    pm = QPixmap(max(1, int(rect.width() * dpr)), max(1, int(rect.height() * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(QColor(WINDOW_BG))
    p = QPainter(pm)
    win.render(p, QPoint(), QRegion(area))      # die linke obere Ecke von area landet bei (0, 0)
    p.end()
    return pm


def snapshot_ok(pm, rect=None):
    """False, wenn das Bild offensichtlich leer ist (z. B. Browser-Fläche, die sich nicht abbilden lässt)."""
    if pm is None or pm.isNull():
        return False
    img = pm.toImage()
    r = rect or QRect(0, 0, img.width(), img.height())
    colors = set()
    for i in range(1, 6):
        for j in range(1, 6):
            x = r.x() + r.width() * i // 6
            y = r.y() + r.height() * j // 6
            if 0 <= x < img.width() and 0 <= y < img.height():
                c = img.pixelColor(x, y)
                colors.add((c.red(), c.green(), c.blue(), c.alpha()))
    return not (len(colors) == 1 and next(iter(colors)) in ((0, 0, 0, 255), (0, 0, 0, 0)))


class SnapshotLayer(QWidget):
    """Liegt während eines Übergangs über den echten Seiten und zeichnet nur die festgehaltenen
    Bilder. Deckend: die Seiten darunter werden in der Zeit gar nicht neu gezeichnet."""
    finished = pyqtSignal()
    RUNNING = _enum(QVariantAnimation, "State", "Running")

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(WA_OPAQUE_PAINT, True)
        self.draw = None              # draw(painter, t) – t läuft von 0 bis 1 (mit Bremskurve)
        self.t = 0.0
        self._done = None
        self.anim = QVariantAnimation(self)
        self.anim.valueChanged.connect(self._value)
        self.anim.finished.connect(self._finish)
        self.hide()

    def active(self):
        return self.isVisible()

    def hold(self, rect, draw, t=0.0):
        """Ohne Animation zeigen (z. B. solange der Finger wischt); Fortschritt über set_t()."""
        self.anim.stop()
        self._done = None
        self.draw = draw
        self.t = float(t)
        self.setAttribute(WA_MOUSE_TRANSPARENT, True)     # der Finger bleibt bei der echten Seite
        self.setGeometry(rect)
        self.show()
        self.raise_()
        self.update()

    def set_t(self, t):
        self.t = float(t)
        self.update()

    def play(self, rect, draw, duration=280, curve="OutCubic", start=0.0, end=1.0, done=None):
        self.anim.stop()
        self.draw = draw
        self._done = done
        self.t = float(start)
        # während der Animation nichts durchlassen: sonst träfe ein Tipp die alte Seite darunter
        self.setAttribute(WA_MOUSE_TRANSPARENT, False)
        self.setGeometry(rect)
        self.anim.setStartValue(float(start))
        self.anim.setEndValue(float(end))
        self.anim.setDuration(max(1, int(duration)))
        self.anim.setEasingCurve(_enum(QEasingCurve, "Type", curve))
        self.show()
        self.raise_()
        self.update()
        self.anim.start()

    def _value(self, value):
        self.t = float(value)
        self.update()

    def finish_now(self):
        """Laufenden Übergang sofort beenden (Endzustand herstellen)."""
        if self.anim.state() == self.RUNNING:
            self.anim.stop()
            self._finish()
        elif self.isVisible():
            self._finish()

    def _finish(self):
        done, self._done = self._done, None
        self.hide()
        self.draw = None
        if done is not None:
            done()
        self.finished.emit()

    def mousePressEvent(self, event):
        event.accept()                 # Tipp während der Animation: verwerfen

    def paintEvent(self, _event):
        p = QPainter(self)
        if self.draw is None:
            p.fillRect(self.rect(), QColor(WINDOW_BG))
        else:
            try:
                self.draw(p, self.t)
            except Exception:  # noqa: BLE001 – ein Zeichenfehler darf die App nicht beenden
                log_error("Übergang")
        p.end()


def _edge_shadow(height):
    """Weicher Schatten an der Kante einer hereinfahrenden Seite."""
    pm = QPixmap(18, max(1, height))
    pm.fill(TRANSPARENT)
    p = QPainter(pm)
    g = QLinearGradient(0, 0, 18, 0)
    g.setColorAt(0, QColor(0, 0, 0, 0))
    g.setColorAt(1, QColor(0, 0, 0, 90))
    p.fillRect(pm.rect(), QBrush(g))
    p.end()
    return pm
NO_FRAME = _enum(QFrame, "Shape", "NoFrame")
SCROLL_GESTURE = _enum(QScroller, "ScrollerGestureType", "LeftMouseButtonGesture")
MERGED_CHANNELS = _enum(QProcess, "ProcessChannelMode", "MergedChannels")
NOT_RUNNING = _enum(QProcess, "ProcessState", "NotRunning")
FAILED_TO_START = _enum(QProcess, "ProcessError", "FailedToStart")
NORMAL_EXIT = _enum(QProcess, "ExitStatus", "NormalExit")
NET_NO_ERROR = _enum(QNetworkReply, "NetworkError", "NoError")
REDIRECT_POLICY = _enum(QNetworkRequest, "RedirectPolicy", "NoLessSafeRedirectPolicy")
HTTP_STATUS_ATTR = _enum(QNetworkRequest, "Attribute", "HttpStatusCodeAttribute")
CONTENT_TYPE_HEADER = _enum(QNetworkRequest, "KnownHeaders", "ContentTypeHeader")
HORIZONTAL = _enum(Qt, "Orientation", "Horizontal")
KEEP_ASPECT_EXPAND = _enum(Qt, "AspectRatioMode", "KeepAspectRatioByExpanding")
KEEP_ASPECT = _enum(Qt, "AspectRatioMode", "KeepAspectRatio")
FAST = _enum(Qt, "TransformationMode", "FastTransformation")
SMOOTH = _enum(Qt, "TransformationMode", "SmoothTransformation")


# WebEngine (Chromium) ist groß und wird erst geladen, wenn es gebraucht wird.
# So erscheint die Startseite sofort.
_WE = None


def prefetch_webengine_files():
    """Liest die großen Browser-Bibliotheken (Chromium, ~150 MB) im Hintergrund von der SD-Karte in
    den Zwischenspeicher des Systems. Das spätere Laden hält die Oberfläche dann viel kürzer an.
    Reines Vorlesen von Dateien – es wird nichts geladen oder ausgeführt."""
    def work():
        try:
            paths = set()
            try:
                import importlib.util
                pkg = "PyQt6" if QT6 else "PyQt5"
                for mod in ("QtWebEngineCore", "QtWebEngineWidgets"):
                    spec = importlib.util.find_spec(f"{pkg}.{mod}")
                    if spec is not None and spec.origin:
                        paths.add(spec.origin)
                base = os.path.dirname(importlib.util.find_spec(pkg).origin or "")
            except (ImportError, ValueError, AttributeError):
                base = ""
            qt = "Qt6" if QT6 else "Qt5"
            dirs = [os.path.join(base, qt, "lib"), "/usr/lib/aarch64-linux-gnu", "/usr/lib/arm-linux-gnueabihf",
                    "/usr/lib/x86_64-linux-gnu", "/usr/lib"]
            pats = [os.path.join(d, f"lib{qt}WebEngine*.so*") for d in dirs]
            for d in (os.path.join(base, qt, "resources"), f"/usr/share/{qt.lower()}/resources"):
                pats += [os.path.join(d, "qtwebengine*.pak"), os.path.join(d, "icudtl.dat")]
            for pat in pats:
                paths.update(glob.glob(pat))
            done = set()
            for path in sorted(paths):
                real = os.path.realpath(path)
                if real in done or not os.path.isfile(real):
                    continue
                done.add(real)
                try:
                    fd = os.open(real, os.O_RDONLY)
                    try:
                        if hasattr(os, "posix_fadvise"):
                            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_WILLNEED)
                        else:
                            while os.read(fd, 1 << 20):
                                pass
                    finally:
                        os.close(fd)
                except OSError:
                    pass
        except Exception:  # noqa: BLE001 – nur ein Bonus
            pass
    threading.Thread(target=work, name="td-vorlesen", daemon=True).start()


def webengine():
    """Liefert (QWebEngineView, QWebEnginePage, QWebEngineProfile)."""
    global _WE
    if _WE is None:
        if QT6:
            from PyQt6.QtWebEngineWidgets import QWebEngineView
            from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
        else:
            from PyQt5.QtWebEngineWidgets import (QWebEngineView, QWebEnginePage, QWebEngineProfile,
                                                  QWebEngineSettings)
        _WE = (QWebEngineView, QWebEnginePage, QWebEngineProfile, QWebEngineSettings)
    return _WE


# ---------------------------------------------------------------------------
# Konstanten
# ---------------------------------------------------------------------------

CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "touchdeck")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
ICON_DIR = os.path.join(CONFIG_DIR, "icons")
BUILTIN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
LOGO_INDEX_FILE = os.path.join(CONFIG_DIR, "logo-index.json")
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "touchdeck")
ICON_INDEX_FILE = os.path.join(CACHE_DIR, "icon-index.json")
MEDIA_PLAYERS = "spotify,chromium,%any"
SPOTIFY_URL = "https://open.spotify.com"
SPOTIFY_TOKEN_FILE = os.path.join(CONFIG_DIR, "spotify.json")
# Spotify läuft im Chromium des Pi (der kann geschützte Musik abspielen).
# „chromium“ oder „chromium-browser“ – TouchDeck nimmt automatisch den, den es gibt.
SPOTIFY_CMD = f"chromium --app={SPOTIFY_URL}"
OLD_SPOTIFY_CMDS = (
    "sh -c 'if command -v chromium-browser >/dev/null; "
    f"then exec chromium-browser --app={SPOTIFY_URL}; "
    f"else exec chromium --app={SPOTIFY_URL}; fi'",
)
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")

# Spotify-Seite (offizielle Web-API, braucht Premium)
SPOTIFY_REDIRECT = "http://127.0.0.1:8888/callback"
SPOTIFY_SCOPES = ("user-read-playback-state user-modify-playback-state user-read-currently-playing "
                  "playlist-read-private playlist-read-collaborative")
SPOTIFY_API = os.environ.get("TOUCHDECK_SPOTIFY_API", "https://api.spotify.com/v1")
SPOTIFY_ACCOUNTS = os.environ.get("TOUCHDECK_SPOTIFY_ACCOUNTS", "https://accounts.spotify.com")
CLIENT_ID_RE = re.compile(r"^[0-9a-f]{32}$")
MAX_LOGO_BYTES = 3 * 1024 * 1024
PIN_ITERATIONS = 120_000
LOGO_BASE = os.environ.get(
    "TOUCHDECK_LOGO_BASE", "https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons")
MAX_CACHED_PAGES = 4  # so viele Webseiten bleiben im Hintergrund geöffnet
IP_PLACEHOLDER = "IP-ADRESSE"

COLORS = ["#2563eb", "#16a34a", "#dc2626", "#ea580c", "#9333ea",
          "#0891b2", "#ca8a04", "#db2777", "#0d9488", "#475569"]

ICONS = ["🐳", "🖥️", "💻", "📁", "🌐", "🔒", "⛏️", "⏹️", "▶️", "🔄",
         "🔌", "🏠", "📊", "📈", "🎵", "🎬", "📷", "💡", "🌡️", "⚙️",
         "🛠️", "📦", "🗄️", "💾", "🖨️", "🎮", "📺", "📻", "☁️", "🔔",
         "📅", "⏰", "🧮", "📝", "🔍", "🚀", "⚡", "🔥", "❄️", "🟢",
         "🔴", "🟡", "⭐", "❤️", "🤖", "🐧", "🍓", "🧠", "📡", "🛡️"]

# Bilder für Buttons ohne eigenes Logo: (Stichwort, Bild). Reihenfolge zählt.
KEYWORD_IMAGES = [
    ("shutdown", "builtin:power"), ("poweroff", "builtin:power"), ("ausschalten", "builtin:power"),
    ("reboot", "builtin:restart"), ("neustart", "builtin:restart"),
    ("docker restart", "builtin:restart"),
    ("docker stop", "builtin:stop"), (" stop", "builtin:stop"),
    ("docker start", "builtin:play"), (" start", "builtin:play"),
    ("apt upgrade", "builtin:update"), ("apt update", "builtin:update"), ("update", "builtin:update"),
    ("miner", "builtin:pickaxe"), ("mining", "builtin:pickaxe"),
    ("x-terminal-emulator", "builtin:console"), ("lxterminal", "builtin:console"),
    ("terminal", "builtin:console"),
    ("pcmanfm", "builtin:folder"), ("dateien", "builtin:folder"), ("files", "builtin:folder"),
    ("temperatur", "builtin:thermometer"), ("vcgencmd", "builtin:thermometer"),
    ("musik", "builtin:music"), ("music", "builtin:music"), ("vlc", "builtin:television"),
]
TYPE_IMAGES = {"web": "builtin:web", "app": "builtin:application", "cmd": "builtin:cog",
               "spotify": "logo-spotify.png", "stats": "builtin:chip", "clock": "",
               "weather": "", "check": "builtin:server", "docker": "logo-docker.png",
               "timer": "builtin:clock-outline", "printer": "logo-bambu-lab.png",
               "tailscale": "logo-tailscale-light.png", "earnwatch": "builtin:earnwatch", "claude": "", "sleep": ""}

TYPES = [("web", "🌐 Webseite"), ("app", "🚀 Programm"), ("cmd", "⚡ Befehl"),
         ("spotify", "🎵 Spotify"), ("stats", "📊 Pi-Status"), ("clock", "🕒 Uhr"),
         ("weather", "🌤 Wetter"), ("check", "🟢 Erreichbar?"), ("docker", "🐳 Docker"),
         ("timer", "⏱ Timer"), ("printer", "🖨️ Bambu-Drucker"), ("tailscale", "🔗 Tailscale"),
         ("earnwatch", "📈 EarnWatch"), ("claude", "✳️ Claude"), ("sleep", "🌙 Ruhemodus")]
TYPE_NAMES = dict(TYPES)
NO_TARGET_TYPES = {"spotify", "stats", "clock", "tailscale", "claude", "sleep"}      # brauchen kein Ziel
WIDGET_TYPES = {"stats", "clock", "weather", "check", "docker", "timer", "printer", "tailscale",
                "earnwatch", "claude"}
SIZES = ["1x1", "2x1", "1x2", "2x2"]
WEATHER_GEO = os.environ.get("TOUCHDECK_WEATHER_GEO", "https://geocoding-api.open-meteo.com/v1/search")
WEATHER_API = os.environ.get("TOUCHDECK_WEATHER_API", "https://api.open-meteo.com/v1/forecast")
WEATHER_CODES = {
    0: ("☀️", "Klar"), 1: ("🌤️", "Überwiegend klar"), 2: ("⛅", "Teils bewölkt"), 3: ("☁️", "Bewölkt"),
    45: ("🌫️", "Nebel"), 48: ("🌫️", "Nebel mit Reif"), 51: ("🌦️", "Leichter Niesel"),
    53: ("🌦️", "Niesel"), 55: ("🌧️", "Starker Niesel"), 56: ("🌧️", "Gefrierender Niesel"),
    57: ("🌧️", "Gefrierender Niesel"), 61: ("🌧️", "Leichter Regen"), 63: ("🌧️", "Regen"),
    65: ("🌧️", "Starker Regen"), 66: ("🌧️", "Gefrierender Regen"), 67: ("🌧️", "Gefrierender Regen"),
    71: ("🌨️", "Leichter Schnee"), 73: ("🌨️", "Schnee"), 75: ("❄️", "Starker Schnee"),
    77: ("🌨️", "Schneegriesel"), 80: ("🌦️", "Regenschauer"), 81: ("🌧️", "Regenschauer"),
    82: ("⛈️", "Heftige Schauer"), 85: ("🌨️", "Schneeschauer"), 86: ("🌨️", "Schneeschauer"),
    95: ("⛈️", "Gewitter"), 96: ("⛈️", "Gewitter mit Hagel"), 99: ("⛈️", "Gewitter mit Hagel"),
}
WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
          "Oktober", "November", "Dezember"]

PLACEHOLDERS = {
    "spotify": "– nicht nötig, öffnet die Spotify-Seite –",
    "stats": "– nicht nötig, zeigt Temperatur, CPU, RAM und Speicher –",
    "clock": "– nicht nötig –",
    "weather": "Ort, z. B. Rostock",
    "check": "Adresse, z. B. http://192.168.2.147:9003 oder 192.168.2.10:22",
    "docker": "leer = dieser Pi, oder ssh://benutzer@server",
    "timer": "Minuten, z. B. 25",
    "printer": "IP Seriennummer Zugangscode, z. B. 192.168.2.60 03919C123456789 12345678",
    "tailscale": "– nicht nötig, zeigt deine Tailscale-Geräte –",
    "earnwatch": "Adresse Schlüssel, z. B. https://earnwatch.tail1234.ts.net ew_…",
    "claude": "– nicht nötig, Claude Code auf dem Mac schickt die Werte (siehe README) –",
    "sleep": "– nicht nötig: Bildschirm aus, bis du ihn antippst –",
    "web": "Adresse, z. B. http://192.168.2.147:9003",
    "app": "Programm, z. B. lxterminal",
    "cmd": "Befehl, z. B. docker restart portainer",
}

# PhoneBox (github.com/ersinkoc/phonebox, MIT) – das Original-Panel im Browser-Panel-Modus
PHONEBOX_URL = "https://127.0.0.1:8766/panel/"

# Fertige Apps und Web-Dienste: (Name, Logo, Ziel, Farbe[, Typ[, Extras]])
WEB_PRESETS = [
    ("PhoneBox", "builtin:monitor-dashboard", PHONEBOX_URL, "#7c3aed", "web",
     {"kiosk": True, "zoom": 1.0, "size": "2x1"}),
    ("Spotify", "spotify", "spotify", "#1db954", "spotify"),
    ("Spotify Webplayer", "spotify", SPOTIFY_CMD, "#1db954", "app"),
    ("Portainer", "portainer", "http://IP-ADRESSE:9000", "#2563eb"),
    ("Proxmox", "proxmox", "https://IP-ADRESSE:8006", "#ea580c"),
    ("Home Assistant", "home-assistant", "http://IP-ADRESSE:8123", "#0891b2"),
    ("Pi-hole", "pi-hole", "http://IP-ADRESSE/admin", "#dc2626"),
    ("AdGuard Home", "adguard-home", "http://IP-ADRESSE:3000", "#16a34a"),
    ("UGREEN NAS", "ugreen-nas", "http://IP-ADRESSE:9999", "#0d9488"),
    ("TrueNAS", "truenas", "http://IP-ADRESSE", "#2563eb"),
    ("OpenMediaVault", "openmediavault", "http://IP-ADRESSE", "#0891b2"),
    ("Umbrel", "umbrel", "http://umbrel.local", "#9333ea"),
    ("Jellyfin", "jellyfin", "http://IP-ADRESSE:8096", "#9333ea"),
    ("Plex", "plex", "http://IP-ADRESSE:32400/web", "#ca8a04"),
    ("Immich", "immich", "http://IP-ADRESSE:2283", "#2563eb"),
    ("Nextcloud", "nextcloud", "http://IP-ADRESSE", "#0891b2"),
    ("Paperless-ngx", "paperless-ngx", "http://IP-ADRESSE:8000", "#16a34a"),
    ("Vaultwarden", "vaultwarden", "https://IP-ADRESSE", "#475569"),
    ("Syncthing", "syncthing", "http://IP-ADRESSE:8384", "#0891b2"),
    ("qBittorrent", "qbittorrent", "http://IP-ADRESSE:8080", "#2563eb"),
    ("Grafana", "grafana", "http://IP-ADRESSE:3000", "#ea580c"),
    ("Uptime Kuma", "uptime-kuma", "http://IP-ADRESSE:3001", "#16a34a"),
    ("Glances", "glances", "http://IP-ADRESSE:61208", "#475569"),
    ("Netdata", "netdata", "http://IP-ADRESSE:19999", "#16a34a"),
    ("Nginx Proxy Manager", "nginx-proxy-manager", "http://IP-ADRESSE:81", "#dc2626"),
    ("Node-RED", "node-red", "http://IP-ADRESSE:1880", "#dc2626"),
    ("ESPHome", "esphome", "http://IP-ADRESSE:6052", "#475569"),
    ("Zigbee2MQTT", "zigbee2mqtt", "http://IP-ADRESSE:8080", "#ca8a04"),
    ("Frigate", "frigate", "http://IP-ADRESSE:5000", "#2563eb"),
    ("n8n", "n8n", "http://IP-ADRESSE:5678", "#db2777"),
    ("Homarr", "homarr", "http://IP-ADRESSE:7575", "#dc2626"),
    ("Code-Server", "code-server", "http://IP-ADRESSE:8443", "#2563eb"),
    ("FileBrowser", "filebrowser", "http://IP-ADRESSE:8080", "#0891b2"),
    ("Duplicati", "duplicati", "http://IP-ADRESSE:8200", "#475569"),
    ("Cockpit", "cockpit", "https://IP-ADRESSE:9090", "#475569"),
    ("Webmin", "webmin", "https://IP-ADRESSE:10000", "#2563eb"),
    ("UniFi", "unifi", "https://IP-ADRESSE:8443", "#2563eb"),
    ("OctoPrint", "octoprint", "http://IP-ADRESSE", "#16a34a"),
]


# ---------------------------------------------------------------------------
# Konfiguration
# ---------------------------------------------------------------------------

def new_id():
    return uuid.uuid4().hex[:8]


def logo_file(slug):
    return f"logo-{slug}.png"


def default_widgets():
    def w(name, icon, image, color, typ, target, size):
        return {"id": new_id(), "name": name, "icon": icon, "image": image, "color": color,
                "type": typ, "target": target, "confirm": False, "size": size}
    return [
        w("Uhr", "🕒", "", "#334155", "clock", "clock", "2x1"),
        w("Pi-Status", "📊", "builtin:chip", "#0f766e", "stats", "stats", "2x1"),
        w("Wetter", "🌤️", "", "#0369a1", "weather", "Rostock", "1x1"),
        w("Docker", "🐳", logo_file("docker"), "#1d4ed8", "docker", "", "1x1"),
        w("Tailscale", "🔗", logo_file("tailscale-light"), "#334155", "tailscale", "tailscale", "1x1"),
    ]


def default_config():
    def b(name, icon, image, color, typ, target, confirm=False):
        return {"id": new_id(), "name": name, "icon": icon, "image": image, "color": color,
                "type": typ, "target": target, "confirm": confirm}

    return {
        "start_fullscreen": False,  # True = beim Start gleich im Vollbild
        "hide_cursor": True,        # Mauszeiger im Vollbild ausblenden
        "web_zoom": 0.8,
        "dashboard": {"enabled": True, "city": "Rostock"},  # Startseite im PhoneBox-Stil
        "preload_web": True,  # Browser-Teil im Hintergrund vorladen (schnelleres Öffnen)
        "media_bar": True,    # Musik-Leiste (Spotify & Co.) anzeigen
        "columns": 0,  # 0 = automatisch
        "rows": 0,     # 0 = automatisch
        "spotify_added": True,
        "auto_images_done": True,
        "widgets_added": True,
        "phonebox_added": True,
        "dashboard_v3": True,
        "tailscale_added": True,
        "buttons": [{"id": new_id(), "name": "PhoneBox", "icon": "📱",
                     "image": "builtin:monitor-dashboard", "color": "#7c3aed", "type": "web",
                     "target": PHONEBOX_URL, "confirm": False, "size": "2x1", "kiosk": True,
                     "zoom": 1.0}] + default_widgets()[3:] + [
            b("Spotify", "🎵", logo_file("spotify"), "#1db954", "spotify", "spotify"),
            b("Portainer", "🐳", logo_file("portainer"), "#2563eb", "web",
              "http://192.168.2.147:9003"),
            b("Proxmox", "🖥️", logo_file("proxmox"), "#ea580c", "web",
              "https://192.168.2.10:8006"),
            b("Terminal", "💻", "builtin:console", "#0d9488", "app", "lxterminal"),
            b("Dateien", "📁", "builtin:folder", "#ca8a04", "app", "pcmanfm"),
            b("Container", "📦", logo_file("docker"), "#9333ea", "cmd",
              "docker ps --format '{{.Names}}' | paste -sd ',' | sed 's/,/, /g'"),
            b("Miner Start", "⛏️", "builtin:play", "#16a34a", "cmd", "docker start crypto-miner"),
            b("Miner Stop", "⏹️", "builtin:stop", "#dc2626", "cmd", "docker stop crypto-miner", True),
            b("Neustart", "🔄", "builtin:restart", "#475569", "cmd", "sudo reboot", True),
            b("Ausschalten", "🔌", "builtin:power", "#dc2626", "cmd", "sudo shutdown -h now", True),
        ],
    }


def private_dir(path):
    """Ordner anlegen, den nur der eigene Benutzer lesen und ändern darf."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def save_config(cfg):
    # Nur der eigene Benutzer darf die Einstellungen lesen/ändern – sonst könnte
    # jemand Befehle in Buttons einschleusen.
    private_dir(CONFIG_DIR)
    tmp = CONFIG_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONFIG_FILE)


def hash_pin(pin, salt=None):
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, PIN_ITERATIONS)
    return {"salt": salt.hex(), "hash": digest.hex()}


def check_pin(pin, stored):
    try:
        salt = bytes.fromhex(stored["salt"])
        expected = bytes.fromhex(stored["hash"])
    except (KeyError, TypeError, ValueError):
        return False
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, PIN_ITERATIONS)
    return hmac.compare_digest(digest, expected)


def clean_env():
    """Umgebung für gestartete Programme – ohne TouchDecks Browser-Schalter."""
    env = dict(os.environ)
    env.pop("QTWEBENGINE_CHROMIUM_FLAGS", None)
    return env


def resolve_program(args):
    """chromium ↔ chromium-browser automatisch austauschen, je nachdem was installiert ist."""
    pairs = {"chromium": "chromium-browser", "chromium-browser": "chromium"}
    if args and args[0] in pairs and not shutil.which(args[0]) and shutil.which(pairs[args[0]]):
        args = [pairs[args[0]]] + args[1:]
    return args


def load_config():
    defaults = default_config()
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg = json.load(f)
    except FileNotFoundError:
        save_config(defaults)
        return defaults
    except (json.JSONDecodeError, OSError):
        # Kaputte Datei sichern und mit Standardwerten weitermachen
        try:
            os.replace(CONFIG_FILE, CONFIG_FILE + ".kaputt")
        except OSError:
            pass
        save_config(defaults)
        return defaults

    cfg.pop("fullscreen", None)  # alte Einstellung (Version 1.0/1.1)
    for key, value in defaults.items():
        if key not in ("buttons", "spotify_added", "auto_images_done", "widgets_added",
                       "phonebox_added", "dashboard_v3", "tailscale_added"):
            cfg.setdefault(key, value)
    cfg.setdefault("buttons", [])
    if not cfg.get("spotify_added"):
        # Ab Version 1.3 gibt es einen Spotify-Button
        cfg["buttons"].insert(0, {
            "id": new_id(), "name": "Spotify", "icon": "🎵", "image": logo_file("spotify"),
            "color": "#1db954", "type": "spotify", "target": "spotify", "confirm": False})
        cfg["spotify_added"] = True
        try:
            save_config(cfg)
        except OSError:
            pass
    if not cfg.get("phonebox_added"):
        # Ab Version 2.1: das Original-PhoneBox als App in TouchDeck
        cfg["buttons"].insert(0, {
            "id": new_id(), "name": "PhoneBox", "icon": "📱", "image": "builtin:monitor-dashboard",
            "color": "#7c3aed", "type": "web", "target": PHONEBOX_URL, "confirm": False,
            "size": "2x1", "kiosk": True, "zoom": 1.0})
        cfg["phonebox_added"] = True
        try:
            save_config(cfg)
        except OSError:
            pass
    if not cfg.get("widgets_added"):
        # Ab Version 2.0: Dashboard-Widgets vorne einfügen
        cfg["buttons"][0:0] = default_widgets()
        cfg["widgets_added"] = True
        try:
            save_config(cfg)
        except OSError:
            pass
    if not cfg.get("dashboard_v3"):
        # Ab Version 3.0 zeigt die Startseite Uhr, Pi-Status und Wetter –
        # die automatisch angelegten Kacheln dafür wären doppelt
        duplicates = {("Uhr", "clock"), ("Pi-Status", "stats"), ("Wetter", "weather")}
        if (cfg.get("dashboard") or {}).get("enabled", True):
            for b in cfg["buttons"]:
                if (b.get("name"), b.get("type")) == ("Wetter", "weather") and str(b.get("target", "")).strip():
                    cfg["dashboard"]["city"] = str(b["target"]).strip()   # Ort vom Wetter-Widget übernehmen
            cfg["buttons"] = [b for b in cfg["buttons"]
                              if (b.get("name"), b.get("type")) not in duplicates]
        cfg["dashboard_v3"] = True
        try:
            save_config(cfg)
        except OSError:
            pass
    if not cfg.get("tailscale_added"):
        # Ab Version 3.1: Tailscale-Kachel (gleich hinter Docker)
        if not any(b.get("type") == "tailscale" for b in cfg["buttons"]):
            pos = next((i + 1 for i, b in enumerate(cfg["buttons"]) if b.get("type") == "docker"),
                       min(1, len(cfg["buttons"])))
            cfg["buttons"].insert(pos, default_widgets()[4])
        cfg["tailscale_added"] = True
        try:
            save_config(cfg)
        except OSError:
            pass
    for btn in cfg["buttons"]:
        btn.setdefault("size", "1x1")
        if btn.get("target") in OLD_SPOTIFY_CMDS + (SPOTIFY_CMD,) and btn.get("name") == "Spotify":
            # Ab Version 1.6 öffnet der Spotify-Button die eingebaute Spotify-Seite
            btn["type"], btn["target"] = "spotify", "spotify"
        elif btn.get("target") in OLD_SPOTIFY_CMDS:
            btn["target"] = SPOTIFY_CMD
        btn.setdefault("id", new_id())
        btn.setdefault("icon", "⭐")
        btn.setdefault("image", "")
        btn.setdefault("color", COLORS[0])
        btn.setdefault("type", "web")
        btn.setdefault("confirm", False)
        btn.setdefault("name", "?")
        btn.setdefault("target", "")
    return cfg


def normalize_url(url):
    url = url.strip()
    if "://" not in url:
        url = "http://" + url
    return url


def is_local_host(host):
    """Selbstsignierte Zertifikate nur im Heimnetz/Tailscale akzeptieren."""
    host = (host or "").strip("[]").lower()
    if not host:
        return False
    try:
        ip = ipaddress.ip_address(host)
        return (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip in ipaddress.ip_network("100.64.0.0/10"))
    except ValueError:
        return "." not in host or host.endswith(
            (".local", ".lan", ".home", ".internal", ".ts.net", ".fritz.box"))


# ---------------------------------------------------------------------------
# Bilder: Logos, Programmsymbole, eigene Bilder
# ---------------------------------------------------------------------------

_icon_index = None
_pixmap_cache = {}


def _svg_supported():
    if QT6:
        from PyQt6.QtGui import QImageReader
    else:
        from PyQt5.QtGui import QImageReader
    return any(bytes(f).lower() == b"svg" for f in QImageReader.supportedImageFormats())


def _build_icon_index():
    """Einmal alle Programmsymbole einsammeln (statt bei jedem Symbol neu zu suchen)."""
    bases = [os.path.expanduser("~/.local/share/icons"), "/usr/share/icons", "/usr/share/pixmaps"]
    stamp = []
    for path in bases + ["/var/lib/dpkg/status"]:
        try:
            stamp.append(int(os.stat(path).st_mtime))
        except OSError:
            stamp.append(0)
    try:
        with open(ICON_INDEX_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("stamp") == stamp:
            return data.get("icons", {})
    except (OSError, ValueError):
        pass

    svg_ok = _svg_supported()
    best = {}
    size_re = re.compile(r"/(\d+)x\d+(?:@\d+)?/")
    for base in bases:
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in ("cursors", "symbolic")]
            for fname in files:
                name, ext = os.path.splitext(fname)
                ext = ext.lower()
                path = os.path.join(root, fname)
                if ext == ".png":
                    m = size_re.search(path)
                    size = int(m.group(1)) if m else 64
                    score = size if size <= 256 else 256 - size / 100
                elif ext == ".svg":
                    score = 300 if svg_ok else -1
                elif ext == ".xpm":
                    score = 5
                else:
                    continue
                if score > best.get(name, (None, -2))[1]:
                    best[name] = (path, score)
    icons = {n: v[0] for n, v in best.items() if v[1] >= 0}
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(ICON_INDEX_FILE, "w", encoding="utf-8") as f:
            json.dump({"stamp": stamp, "icons": icons}, f)
    except OSError:
        pass
    return icons


def _find_icon_file(name):
    """Sucht ein Programmsymbol, falls Qt das Theme nicht kennt."""
    global _icon_index
    if _icon_index is None:
        _icon_index = _build_icon_index()
    return _icon_index.get(name)


def image_path(image):
    if not image or image.startswith("theme:"):
        return None
    if image.startswith("builtin:"):
        return os.path.join(BUILTIN_DIR, image[8:] + ".png")
    return image if os.path.isabs(image) else os.path.join(ICON_DIR, image)


def builtin_icons():
    try:
        return sorted(f[:-4] for f in os.listdir(BUILTIN_DIR) if f.endswith(".png"))
    except OSError:
        return []


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def auto_image(btn, logo_names):
    """Sucht ein passendes Bild: erst ein echtes Logo, dann ein Symbol, sonst ein Standardbild."""
    typ = btn.get("type", "web")
    name = btn.get("name", "")
    target = btn.get("target", "")
    text = f" {name} {target} ".lower()
    names = set(logo_names or ())

    candidates = [_slug(name), _slug(name.split(" ")[0]) if " " in name else ""]
    if typ == "app":
        try:
            parts = shlex.split(target)
        except ValueError:
            parts = []
        if parts:
            candidates.append(_slug(os.path.basename(parts[-1] if parts[0] in ("x-terminal-emulator", "sh") else parts[0])))
    logo = next((c for c in candidates if c and len(c) >= 3 and c in names), None)

    keyword = next((img for kw, img in KEYWORD_IMAGES if kw in text), None)
    if typ == "cmd":
        return keyword or (logo_file(logo) if logo else None) or TYPE_IMAGES["cmd"]
    if typ in WIDGET_TYPES:
        return TYPE_IMAGES.get(typ, "")
    return (logo_file(logo) if logo else None) or keyword or TYPE_IMAGES.get(typ, "builtin:star")


def image_pixmap(image, size):
    """Liefert ein Bild für einen Button oder None (dann wird das Emoji gezeigt)."""
    if not image:
        return None
    if image.startswith("theme:"):
        key = (image, size)
    else:
        path = image_path(image)
        try:
            key = (path, os.stat(path).st_mtime, size)
        except (OSError, TypeError):
            return None
    pm = _pixmap_cache.get(key)
    if pm is not None:
        return pm

    if image.startswith("theme:"):
        name = image[6:]
        icon = QIcon.fromTheme(name)
        if icon.isNull():
            found = _find_icon_file(name)
            if not found:
                return None
            icon = QIcon(found)
    else:
        icon = QIcon(path)
    if icon.isNull():
        return None
    pm = icon.pixmap(QSize(size, size))
    if pm.isNull():
        return None
    if len(_pixmap_cache) > 500:
        _pixmap_cache.clear()
    _pixmap_cache[key] = pm
    return pm


def setup_icon_theme():
    if hasattr(QIcon, "setFallbackThemeName"):
        QIcon.setFallbackThemeName("hicolor")
    if not QIcon.themeName() or QIcon.themeName() == "hicolor":
        for theme in ("PiXflat", "PiXnoir", "Adwaita", "elementary-xfce", "gnome"):
            if os.path.isdir(os.path.join("/usr/share/icons", theme)):
                QIcon.setThemeName(theme)
                break


def _parse_desktop_file(path):
    entry = {}
    in_section = False
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("["):
                    in_section = line == "[Desktop Entry]"
                    continue
                if not in_section or "=" not in line or line.startswith("#"):
                    continue
                key, value = line.split("=", 1)
                entry.setdefault(key.strip(), value.strip())
    except OSError:
        return None
    return entry


def scan_desktop_apps():
    """Alle installierten Programme mit Name, Startbefehl und Symbol."""
    folders = [
        "/usr/share/applications",
        "/usr/local/share/applications",
        "/var/lib/flatpak/exports/share/applications",
        os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),
        os.path.expanduser("~/.local/share/applications"),
    ]
    lang = (os.environ.get("LANG") or "de")[:2]
    apps = {}
    for folder in folders:
        for path in sorted(glob.glob(os.path.join(folder, "*.desktop"))):
            entry = _parse_desktop_file(path)
            if not entry or entry.get("Type", "Application") != "Application":
                continue
            if entry.get("NoDisplay", "").lower() == "true" or entry.get("Hidden", "").lower() == "true":
                continue
            exe = entry.get("Exec", "")
            exe = re.sub(r"%[fFuUickdDnNvm]", "", exe).replace("%%", "%")
            exe = " ".join(exe.split())
            if not exe or os.path.basename(path) == "touchdeck.desktop":
                continue
            if entry.get("Terminal", "").lower() == "true":
                exe = "x-terminal-emulator -e " + exe
            name = entry.get(f"Name[{lang}]") or entry.get("Name") or os.path.basename(path)[:-8]
            icon = entry.get("Icon", "")
            image = icon if icon.startswith("/") else (f"theme:{icon}" if icon else "")
            apps[os.path.basename(path)] = {"name": name, "target": exe, "image": image}
    return sorted(apps.values(), key=lambda a: a["name"].casefold())


class LogoService(QObject):
    """Lädt Logos aus der Sammlung „dashboard-icons“ und speichert sie lokal."""
    index_changed = pyqtSignal(str)  # "" = ok, sonst Fehlermeldung

    def __init__(self, parent=None):
        super().__init__(parent)
        self.nam = QNetworkAccessManager(self)
        if hasattr(self.nam, "setRedirectPolicy"):
            self.nam.setRedirectPolicy(REDIRECT_POLICY)
        self.names = []
        self.cache_time = 0
        self.loading = False
        self.pending = {}
        try:
            with open(LOGO_INDEX_FILE, encoding="utf-8") as f:
                data = json.load(f)
            self.names = [n for n in data.get("names", []) if isinstance(n, str) and SLUG_RE.match(n)]
            self.cache_time = float(data.get("time", 0))
        except (OSError, ValueError):
            pass

    def ensure_index(self):
        fresh = self.names and time.time() - self.cache_time < 7 * 86400
        if fresh:
            self.index_changed.emit("")
            return
        if self.loading:
            return
        self.loading = True
        reply = self.nam.get(QNetworkRequest(QUrl(LOGO_BASE + "/tree.json")))
        reply.finished.connect(lambda r=reply: self._index_done(r))

    def _index_done(self, reply):
        self.loading = False
        err = reply.error()
        data = bytes(reply.readAll())
        reply.deleteLater()
        if err != NET_NO_ERROR:
            self.index_changed.emit("" if self.names else
                                    "Logo-Liste konnte nicht geladen werden – Internet prüfen")
            return
        try:
            png = json.loads(data.decode("utf-8")).get("png", [])
        except (ValueError, AttributeError):
            self.index_changed.emit("Logo-Liste ist fehlerhaft")
            return
        self.names = sorted(n[:-4] for n in png
                            if isinstance(n, str) and n.endswith(".png") and SLUG_RE.match(n[:-4]))
        self.cache_time = time.time()
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(LOGO_INDEX_FILE, "w", encoding="utf-8") as f:
                json.dump({"time": self.cache_time, "names": self.names}, f)
        except OSError:
            pass
        self.index_changed.emit("")

    def search(self, query, limit=30):
        q = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")
        if not q:
            return []
        variant = q.endswith(("-light", "-dark"))
        hits = [n for n in self.names
                if q in n and (variant or not n.endswith(("-light", "-dark")))]
        hits.sort(key=lambda n: (n != q, not n.startswith(q), len(n), n))
        return hits[:limit]

    def fetch(self, slug, callback):
        """Ruft callback(pfad) auf, sobald das Logo lokal liegt (oder None bei Fehler)."""
        if not isinstance(slug, str) or not SLUG_RE.match(slug):
            callback(None)  # nur harmlose Namen – kein Zugriff auf andere Ordner
            return
        path = os.path.join(ICON_DIR, logo_file(slug))
        if os.path.isfile(path):
            callback(path)
            return
        if slug in self.pending:
            self.pending[slug].append(callback)
            return
        self.pending[slug] = [callback]
        reply = self.nam.get(QNetworkRequest(QUrl(f"{LOGO_BASE}/png/{slug}.png")))
        reply.finished.connect(lambda r=reply, s=slug: self._file_done(r, s))

    def _file_done(self, reply, slug):
        ok = reply.error() == NET_NO_ERROR
        data = bytes(reply.readAll())
        reply.deleteLater()
        path = None
        if ok and len(data) <= MAX_LOGO_BYTES and data.startswith(b"\x89PNG\r\n\x1a\n"):
            try:
                os.makedirs(ICON_DIR, exist_ok=True)
                path = os.path.join(ICON_DIR, logo_file(slug))
                with open(path + ".tmp", "wb") as f:
                    f.write(data)
                os.replace(path + ".tmp", path)
            except OSError:
                path = None
        for cb in self.pending.pop(slug, []):
            try:
                cb(path)
            except RuntimeError:
                pass  # Fenster/Knopf gibt es inzwischen nicht mehr


# ---------------------------------------------------------------------------
# Aussehen
# ---------------------------------------------------------------------------

APP_STYLE = """
QMainWindow { background: #0f172a; }
QWidget { color: #e2e8f0; font-size: 16px; }
QLabel { background: transparent; }
QPushButton { background: #1e293b; border: none; border-radius: 10px; padding: 6px 12px; }
QPushButton:pressed { background: #475569; }
QPushButton:checked { background: #2563eb; color: white; }
QLineEdit { background: #1e293b; border: 2px solid #334155; border-radius: 10px;
            padding: 2px 10px; font-size: 18px; selection-background-color: #2563eb; }
QLineEdit:focus { border-color: #3b82f6; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 26px; height: 26px; }
QToolButton { background: #1e293b; border: none; border-radius: 10px; font-size: 12px; }
QToolButton:pressed { background: #475569; }
QScrollArea { background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { width: 10px; background: transparent; }
QScrollBar::handle:vertical { background: #475569; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
"""


def plain_label(text="", style=""):
    lbl = QLabel(text)
    lbl.setTextFormat(PLAIN_TEXT)
    if style:
        lbl.setStyleSheet(style)
    return lbl


def touch_button(text, height=40, style=""):
    btn = QPushButton(text)
    btn.setFocusPolicy(NO_FOCUS)
    btn.setMinimumHeight(height)
    if style:
        btn.setStyleSheet(style)
    return btn


# ---------------------------------------------------------------------------
# Kachel
# ---------------------------------------------------------------------------

class Tile(QPushButton):
    tapped = pyqtSignal()
    held = pyqtSignal()

    def __init__(self, icon, name, color, image="", edit_mode=False, parent=None):
        super().__init__(parent)
        self.icon_text = icon or ""
        self.image = image or ""
        self.base_color = color
        self.edit_mode = edit_mode
        self.alert = False
        self.live = False
        self.setFocusPolicy(NO_FOCUS)
        self.setSizePolicy(EXPANDING, EXPANDING)
        self.setMinimumSize(60, 60)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)
        self.icon_lbl = plain_label(self.icon_text)
        self.name_lbl = plain_label(name, "font-size: 15px; font-weight: 600; color: white;")
        self.name_lbl.setWordWrap(True)
        for lbl in (self.icon_lbl, self.name_lbl):
            lbl.setAlignment(ALIGN_CENTER)
            lbl.setAttribute(WA_MOUSE_TRANSPARENT, True)
        self.sub_lbl = plain_label("", "font-size: 13px; color: rgba(255,255,255,0.85);")
        self.sub_lbl.setWordWrap(True)
        self.sub_lbl.setAlignment(ALIGN_CENTER)
        self.sub_lbl.setAttribute(WA_MOUSE_TRANSPARENT, True)
        self.sub_lbl.hide()
        lay.addStretch(1)
        lay.addWidget(self.icon_lbl)
        lay.addWidget(self.name_lbl)
        lay.addWidget(self.sub_lbl)
        lay.addStretch(1)
        self._restyle()
        self._held = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(650)
        self._timer.timeout.connect(self._on_hold)
        self.pressed.connect(self._on_press)
        self.released.connect(self._timer.stop)
        self.clicked.connect(self._on_click)

    def _restyle(self):
        base = QColor("#b91c1c" if self.alert else self.base_color)
        if not base.isValid():
            base = QColor(COLORS[0])
        border = "3px dashed rgba(255,255,255,0.8)" if self.edit_mode else "none"
        self.setStyleSheet(
            f"QPushButton {{ background: {base.name()}; border: {border}; border-radius: 16px; }}"
            f"QPushButton:pressed {{ background: {base.darker(150).name()}; }}"
        )

    def set_live(self, main, sub="", alert=None, icon_text=None):
        """Live-Wert anzeigen (für Widgets wie Uhr, Wetter, Pi-Status)."""
        self.live = True
        self.name_lbl.setText(main)
        self.sub_lbl.setText(sub)
        self.sub_lbl.setVisible(bool(sub))
        if icon_text is not None and icon_text != self.icon_text:
            self.icon_text = icon_text
            if not self.image:
                self.icon_lbl.setText(icon_text)
        self.icon_lbl.setVisible(bool(self.image or self.icon_text))
        if alert is not None and alert != self.alert:
            self.alert = alert
            self._restyle()
        self._scale_fonts()

    def _scale_fonts(self):
        h = self.height()
        if self.live:
            main = max(17, min(54, int(h * 0.24)))
            sub = max(12, min(18, int(h * 0.09)))
            if getattr(self, "_font_key", None) == (main, sub):
                return                      # unverändert: kein teures setStyleSheet
            self._font_key = (main, sub)
            self.name_lbl.setStyleSheet(f"font-size: {main}px; font-weight: 700; color: white;")
            self.sub_lbl.setStyleSheet(f"font-size: {sub}px; color: rgba(255,255,255,0.88);")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        factor = 0.26 if self.live else 0.40
        size = max(20, min(64, int(min(self.height(), self.width()) * factor)))
        self._scale_fonts()
        if self.live and not self.image and not self.icon_text:
            self.icon_lbl.hide()
            return
        self.icon_lbl.show()
        pm = image_pixmap(self.image, size) if self.image else None
        if pm is not None:
            self.icon_lbl.setStyleSheet("")
            self.icon_lbl.setPixmap(pm)
        else:
            self.icon_lbl.setText(self.icon_text)
            self.icon_lbl.setStyleSheet(f"font-size: {int(size * 0.8)}px;")

    def _on_press(self):
        self._held = False
        self._timer.start()

    def _on_hold(self):
        if self.isDown():
            self._held = True
            self.setDown(False)
            self.held.emit()

    def _on_click(self):
        self._timer.stop()
        if not self._held:
            self.tapped.emit()


class EarnTile(Tile):
    """EarnWatch im Kleinformat: die hellgrüne Guthaben-Karte mit Gesamtguthaben und Tagessäulen."""

    INK = QColor(10, 13, 17)

    def __init__(self, icon, name, color, image="", edit_mode=False, parent=None):
        super().__init__(icon, name, color, image, edit_mode, parent)
        for lbl in (self.icon_lbl, self.name_lbl, self.sub_lbl):
            lbl.hide()
        self.data = None
        self.status = ""

    def _restyle(self):
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self.update()

    def set_live(self, main, sub="", alert=None, icon_text=None):
        self.live = True
        self.status = sub
        if alert is not None:
            self.alert = alert
        self.update()

    def set_earn(self, data):
        self.data = data
        self.update()

    def resizeEvent(self, event):
        QPushButton.resizeEvent(self, event)

    def _font(self, px, weight=700):
        f = QFont(self.font())
        f.setPixelSize(max(9, int(px)))
        f.setBold(weight >= 600)
        try:
            f.setLetterSpacing(_enum(QFont, "SpacingType", "PercentageSpacing"), 97 if px > 24 else 100)
        except (AttributeError, TypeError):
            pass
        return f

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(ANTIALIAS)
        w, h = self.width(), self.height()
        path = QPainterPath()
        path.addRoundedRect(1, 1, w - 2, h - 2, 16, 16)
        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0.0, QColor(220, 255, 140))
        grad.setColorAt(0.45, QColor(200, 245, 90))
        grad.setColorAt(1.0, QColor(150, 220, 60))
        p.fillPath(path, QBrush(grad))
        shine = QLinearGradient(0, 0, 0, h * 0.4)
        shine.setColorAt(0, QColor(255, 255, 255, 110))
        shine.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillPath(path, QBrush(shine))
        if self.isDown():
            p.fillPath(path, QColor(0, 0, 0, 40))
        if self.edit_mode:
            pen = QPen(QColor(255, 255, 255, 220))
            pen.setWidth(3)
            pen.setStyle(_enum(Qt, "PenStyle", "DashLine"))
            p.setPen(pen)
            p.drawPath(path)

        pad = max(10, int(min(w, h) * 0.09))
        x0, x1 = pad, w - pad
        left = _enum(Qt, "AlignmentFlag", "AlignLeft") | _enum(Qt, "AlignmentFlag", "AlignVCenter")
        right = _enum(Qt, "AlignmentFlag", "AlignRight") | _enum(Qt, "AlignmentFlag", "AlignVCenter")
        d = self.data or {}

        # Kopfzeile: „Guthaben gesamt“ links, Hinweis-Pille rechts
        top_h = max(14, min(26, int(h * 0.13)))
        elide = _enum(Qt, "TextElideMode", "ElideRight")
        if self.alert and self.status:
            tag = self.status.split(" · ")[-1] if d else "offline"
        elif d.get("devices_total"):
            tag = f"{d.get('devices_online', 0)} / {d['devices_total']} online"
        else:
            tag = ""
        tw = 0
        if tag:
            tf = self._font(top_h * 0.7, 600)
            p.setFont(tf)
            tw = min(QFontMetrics(tf).horizontalAdvance(tag) + top_h, int((x1 - x0) * 0.55))
            rect = QRect(x1 - tw, pad, tw, top_h)
            pill = QPainterPath()
            pill.addRoundedRect(rect.x(), rect.y(), rect.width(), rect.height(), top_h / 2, top_h / 2)
            p.fillPath(pill, QColor(185, 28, 28, 230) if self.alert else QColor(10, 13, 17, 28))
            p.setPen(QColor("white") if self.alert else self.INK)
            p.drawText(rect, ALIGN_CENTER, QFontMetrics(tf).elidedText(tag, elide, tw - top_h // 2))
        # EarnWatch-Logo (grünes Quadrat mit Pfeil) – auf der hellgrünen Karte dunkel
        ls = top_h
        logo = QPainterPath()
        logo.addRoundedRect(x0, pad, ls, ls, ls * 0.27, ls * 0.27)
        p.fillPath(logo, self.INK)
        arrow = QPainterPath()
        pts = [(7, 21), (13, 15), (17, 19), (25, 10)]
        for i, (ax, ay) in enumerate(pts):
            px, py = x0 + ls * ax / 32, pad + ls * ay / 32
            arrow.moveTo(px, py) if i == 0 else arrow.lineTo(px, py)
        apen = QPen(QColor(200, 245, 90))
        apen.setWidthF(max(1.5, ls * 3 / 32))
        apen.setCapStyle(_enum(Qt, "PenCapStyle", "RoundCap"))
        apen.setJoinStyle(_enum(Qt, "PenJoinStyle", "RoundJoin"))
        p.setPen(apen)
        p.drawPath(arrow)
        x_title = x0 + ls + max(5, int(ls * 0.35))

        hf = self._font(top_h * 0.8, 600)
        room = x1 - x_title - tw - (8 if tw else 0)
        fm = QFontMetrics(hf)
        title = next((t for t in ("Guthaben gesamt", "Guthaben") if fm.horizontalAdvance(t) <= room), "")
        p.setFont(hf)
        p.setPen(self.INK)
        p.drawText(QRect(x_title, pad, room, top_h), left, fm.elidedText(title, elide, room))

        # Große Zahl (Gesamtguthaben) + heute
        big_y = pad + top_h + max(2, int(h * 0.03))
        big_h = max(22, int(h * (0.30 if h < 220 else 0.22)))
        if d:
            big = str(d.get("balance_fmt", "–"))
            week = f"+{d.get('today_fmt', '–')} heute"
        else:
            big, week = "–", ""
        p.setPen(self.INK)
        bf = self._font(big_h)
        while QFontMetrics(bf).horizontalAdvance(big) > (x1 - x0) * (0.62 if week and w > 1.6 * h else 1.0) \
                and bf.pixelSize() > 14:
            bf.setPixelSize(bf.pixelSize() - 2)
        p.setFont(bf)
        p.drawText(QRect(x0, big_y, x1 - x0, big_h), left, big)
        if week and w > 1.6 * h:
            p.setFont(self._font(big_h * 0.36, 600))
            ink = QColor(self.INK)
            ink.setAlpha(170)
            p.setPen(ink)
            p.drawText(QRect(x0, big_y, x1 - x0, big_h), right, week)

        line_h = 0
        if week and w <= 1.6 * h and h >= 200:
            line_h = max(14, int(big_h * 0.4))
            p.setFont(self._font(line_h * 0.9, 600))
            ink = QColor(self.INK)
            ink.setAlpha(170)
            p.setPen(ink)
            lf = self._font(line_h * 0.75, 600)
            p.setFont(lf)
            p.drawText(QRect(x0, big_y + big_h, x1 - x0, line_h), left, QFontMetrics(lf).elidedText(
                f"{week} · Woche {d.get('week_fmt', '–')}", elide, x1 - x0))

        # Tagessäulen (letzte Tage, heute rechts)
        chart_top = big_y + big_h + line_h + max(4, int(h * 0.05))
        chart_h = h - pad - chart_top
        days = [float(v or 0) for v in (d.get("days") or []) if isinstance(v, (int, float))]
        if chart_h >= 10:
            if days:
                gap = 3 if w > 200 else 2
                n = max(7, min(len(days), int((x1 - x0 + gap) / (5 + gap))))
                vals = days[-n:]
                vmax = max(vals) if max(vals) > 0 else 1
                bw = (x1 - x0 - gap * (len(vals) - 1)) / len(vals)
                for i, v in enumerate(vals):
                    bh = max(3.0, chart_h * v / vmax)
                    col = QColor(10, 13, 17, 200 if i < len(vals) - 1 else 255)
                    bar = QPainterPath()
                    bar.addRoundedRect(x0 + i * (bw + gap), chart_top + chart_h - bh, bw, bh, 2, 2)
                    p.fillPath(bar, col)
            else:
                p.setFont(self._font(max(11, chart_h * 0.3), 500))
                ink = QColor(self.INK)
                ink.setAlpha(150)
                p.setPen(ink)
                msg = self.status if (self.alert or not d) else "Graph: EarnWatch aktualisieren"
                p.drawText(QRect(x0, chart_top, x1 - x0, chart_h), left | _enum(Qt, "TextFlag", "TextWordWrap"),
                           msg or "lädt …")
        p.end()


class PrinterTile(Tile):
    """Bambu-Drucker im Stil eines runden Status-Displays: schwarzer Grund, großer Fortschrittsring,
    Restzeit, Schicht, Düse/Bett und AMS-Farben. Quadratisch = alles im Ring, breit = Ring links + Infos."""

    STATE_COLORS = {"RUNNING": QColor(34, 197, 94), "PREPARE": QColor(56, 189, 248), "PAUSE": QColor(245, 158, 11),
                    "FAILED": QColor(239, 68, 68), "FINISH": QColor(34, 197, 94)}

    def __init__(self, icon, name, color, image="", edit_mode=False, parent=None):
        super().__init__(icon, name, color, image, edit_mode, parent)
        for lbl in (self.icon_lbl, self.name_lbl, self.sub_lbl):
            lbl.hide()
        self.info = None
        self.title = name
        self.status = ""

    def _restyle(self):
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self.update()

    def set_live(self, main, sub="", alert=None, icon_text=None):
        self.live = True
        self.status = sub or main
        if alert is not None:
            self.alert = alert
        self.update()

    def set_printer(self, info):
        self.info = info
        self.update()

    def resizeEvent(self, event):
        QPushButton.resizeEvent(self, event)

    def _font(self, px, bold=True):
        f = QFont(self.font())
        f.setPixelSize(max(9, int(px)))
        f.setBold(bold)
        return f

    def _text(self, p, rect, text, px, color, align=ALIGN_CENTER, bold=True, min_px=9):
        f = self._font(px, bold)
        fm = QFontMetrics(f)
        while fm.horizontalAdvance(text) > rect.width() and f.pixelSize() > min_px:
            f.setPixelSize(f.pixelSize() - 1)
            fm = QFontMetrics(f)
        p.setFont(f)
        p.setPen(color)
        p.drawText(rect, align, fm.elidedText(text, _enum(Qt, "TextElideMode", "ElideRight"), rect.width()))

    def _ring(self, p, cx, cy, r, frac, color, width):
        cap = _enum(Qt, "PenCapStyle", "RoundCap")
        track = QPen(QColor(255, 255, 255, 34))
        track.setWidthF(width)
        p.setPen(track)
        p.setBrush(QBrush())
        rect = QRect(int(cx - r), int(cy - r), int(2 * r), int(2 * r))
        p.drawEllipse(rect)
        if frac > 0:
            pen = QPen(color)
            pen.setWidthF(width)
            pen.setCapStyle(cap)
            p.setPen(pen)
            p.drawArc(rect, 90 * 16, -int(360 * 16 * min(1.0, frac)))

    def _trays(self, p, x, y, w, size, trays):
        if not trays:
            return
        gap = max(4, size * 0.45)
        total = len(trays) * size + (len(trays) - 1) * gap
        if total > w:
            size = max(8, (w - (len(trays) - 1) * 4) / len(trays))
            gap = 4
            total = len(trays) * size + (len(trays) - 1) * gap
        sx = x + (w - total) / 2
        for i, t in enumerate(trays):
            cx = sx + i * (size + gap)
            path = QPainterPath()
            path.addRoundedRect(cx, y, size, size, size * 0.3, size * 0.3)
            col = QColor(t["color"]) if t.get("color") else QColor(70, 70, 70)
            p.fillPath(path, col)
            pen = QPen(QColor(255, 255, 255, 235) if t.get("active") else QColor(255, 255, 255, 50))
            pen.setWidthF(2.4 if t.get("active") else 1)
            p.setPen(pen)
            p.setBrush(QBrush())
            p.drawPath(path)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(ANTIALIAS)
        w, h = self.width(), self.height()
        bg = QPainterPath()
        bg.addRoundedRect(1, 1, w - 2, h - 2, 16, 16)
        p.fillPath(bg, QColor(6, 8, 12))
        if self.isDown():
            p.fillPath(bg, QColor(255, 255, 255, 25))
        if self.edit_mode:
            pen = QPen(QColor(255, 255, 255, 220))
            pen.setWidth(3)
            pen.setStyle(_enum(Qt, "PenStyle", "DashLine"))
            p.setPen(pen)
            p.drawPath(bg)

        info = self.info or {}
        state = info.get("state", "")
        printing = state in ("RUNNING", "PAUSE", "PREPARE")
        frac = (info.get("percent") or 0) / 100 if (printing or state == "FINISH") else 0
        if state == "FINISH":
            frac = 1.0
        col = self.STATE_COLORS.get(state, QColor(148, 163, 184))
        if state == "FAILED" and not info.get("problem"):
            col = QColor(148, 163, 184)          # abgebrochen: grau statt rot
        white, dim = QColor(255, 255, 255), QColor(255, 255, 255, 150)
        if not info.get("online") and not state:
            state_text = info.get("error") or self.status or "offline"
        else:
            state_text = info.get("state_text") or self.status
        pct = f"{info['percent']:.0f} %" if printing and info.get("percent") is not None else \
            ("100 %" if state == "FINISH" else "")
        rem = info.get("remaining")
        rem_txt = _fmt_duration(rem * 60) if printing and rem else ""
        done_at = (datetime.now() + timedelta(minutes=rem)).strftime("%H:%M") if printing and rem else ""
        layer = ""
        if printing and info.get("layers"):
            layer = f"Schicht {info.get('layer') or 0} / {info['layers']}"
        noz, bed = info.get("nozzle"), info.get("bed")
        noz_txt = f"{noz:.0f}°" if noz is not None else "–"
        bed_txt = f"{bed:.0f}°" if bed is not None else "–"
        trays = info.get("trays") or []
        name = info.get("file") or self.title

        if w >= 1.45 * h:
            # breit: Ring links, Infos rechts
            pad = max(8, int(h * 0.07))
            r = (h - 2 * pad) / 2
            ring_w = max(5, r * 0.13)
            cx, cy = pad + r, h / 2
            self._ring(p, cx, cy, r - ring_w / 2, frac, col, ring_w)
            inner = int((r - ring_w) * 1.5)
            self._text(p, QRect(int(cx - inner / 2), int(cy - r * 0.42), inner, int(r * 0.5)),
                       pct or "🖨", r * 0.36, white)
            self._text(p, QRect(int(cx - inner / 2), int(cy + r * 0.08), inner, int(r * 0.3)),
                       state_text, r * 0.17, col if state else dim, bold=False)
            x0 = int(pad * 2 + 2 * r)
            cw = w - x0 - pad
            line = max(14, int(h * 0.13))
            y = pad
            left = _enum(Qt, "AlignmentFlag", "AlignLeft") | _enum(Qt, "AlignmentFlag", "AlignVCenter")
            self._text(p, QRect(x0, y, cw, line), name, line * 0.8, dim, left, bold=False)
            y += line + 2
            big = rem_txt or state_text
            self._text(p, QRect(x0, y, cw, int(line * 1.7)), big, line * 1.45, white, left)
            y += int(line * 1.7)
            sub = " · ".join(t for t in (f"fertig {done_at}" if done_at else "", layer) if t)
            if sub:
                self._text(p, QRect(x0, y, cw, line), sub, line * 0.78, dim, left, bold=False)
                y += line + 2
            self._text(p, QRect(x0, y, cw, line), f"🔥 Düse {noz_txt}   ▤ Bett {bed_txt}", line * 0.78, white,
                       left, bold=False)
            y += line + max(4, int(line * 0.4))
            if trays and y + line * 0.9 <= h - pad + 2:
                size = min(line * 0.9, h - pad - y)
                total = len(trays) * size + (len(trays) - 1) * size * 0.45
                self._trays(p, x0, y, min(cw, total), size, trays)
        else:
            # quadratisch/hoch: rundes Display wie ein Status-Puck
            d = min(w, h) - 10
            r = d / 2
            cx, cy = w / 2, h / 2
            disc = QPainterPath()
            disc.addEllipse(cx - r, cy - r, d, d)
            p.fillPath(disc, QColor(0, 0, 0))
            ring_w = max(5, r * 0.075)
            self._ring(p, cx, cy, r - ring_w, frac, col, ring_w)
            ir = r - ring_w * 2.2      # Innenradius
            u = ir / 10                # Raster für Schrift und Abstände
            self._text(p, QRect(int(cx - ir * 0.7), int(cy - ir * 0.86), int(ir * 1.4), int(u * 3.2)),
                       pct or "–", u * 2.6, white)
            self._text(p, QRect(int(cx - ir * 0.75), int(cy - ir * 0.5), int(ir * 1.5), int(u * 1.8)),
                       state_text, u * 1.35, col if state else dim, bold=False)
            # Mitte: AMS-Farben oder Druckername
            if trays:
                self._trays(p, cx - ir * 0.62, cy - u * 1.1, ir * 1.24, u * 2.2, trays)
            else:
                self._text(p, QRect(int(cx - ir * 0.6), int(cy - u * 1.1), int(ir * 1.2), int(u * 2.2)),
                           self.title, u * 1.4, dim, bold=False)
            # links Düse, rechts Bett
            self._text(p, QRect(int(cx - ir * 0.98), int(cy + u * 1.6), int(ir * 0.9), int(u * 1.9)),
                       f"🔥 {noz_txt}", u * 1.45, white)
            self._text(p, QRect(int(cx + ir * 0.08), int(cy + u * 1.6), int(ir * 0.9), int(u * 1.9)),
                       f"▤ {bed_txt}", u * 1.45, white)
            if layer:
                self._text(p, QRect(int(cx - ir * 0.7), int(cy + u * 3.8), int(ir * 1.4), int(u * 1.7)),
                           layer, u * 1.25, dim, bold=False)
            if rem_txt:
                self._text(p, QRect(int(cx - ir * 0.62), int(cy + u * 5.8), int(ir * 1.24), int(u * 2.2)),
                           f"⏱ {rem_txt}", u * 1.6, QColor(56, 189, 248))
        p.end()


class ClaudeTile(Tile):
    """Claude-Verbrauch im Stil eines Usage-Meters: 5-Stunden- und Wochenlimit als Balken,
    Rücksetzzeit, 🔥 bei zu schnellem Verbrauch, darüber der Zustand von Claude Code."""

    ORANGE = QColor("#d97757")
    WINDOWS = (("five_hour", "5 Std", 5 * 3600), ("seven_day", "Woche", 7 * 86400))

    def __init__(self, icon, name, color, image="", edit_mode=False, parent=None):
        super().__init__(icon, name, color, image, edit_mode, parent)
        for lbl in (self.icon_lbl, self.name_lbl, self.sub_lbl):
            lbl.hide()
        self.data = {}

    def _restyle(self):
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self.update()

    def set_live(self, main, sub="", alert=None, icon_text=None):
        self.live = True
        self.update()

    def set_claude(self, data):
        self.data = data or {}
        self.update()

    def resizeEvent(self, event):
        QPushButton.resizeEvent(self, event)

    @staticmethod
    def level_color(pct):
        if pct >= 90:
            return QColor("#ef4444")
        if pct >= 75:
            return QColor("#f59e0b")
        return QColor("#22c55e")

    def _font(self, px, bold=True):
        f = QFont(self.font())
        f.setPixelSize(max(9, int(px)))
        f.setBold(bold)
        return f

    def _star(self, p, cx, cy, r):
        pen = QPen(self.ORANGE)
        pen.setWidthF(max(1.6, r * 0.32))
        pen.setCapStyle(_enum(Qt, "PenCapStyle", "RoundCap"))
        p.setPen(pen)
        import math
        for i in range(6):
            a = math.pi * i / 6
            dx, dy = math.cos(a) * r, math.sin(a) * r
            p.drawLine(QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(ANTIALIAS)
        w, h = self.width(), self.height()
        bg = QPainterPath()
        bg.addRoundedRect(1, 1, w - 2, h - 2, 16, 16)
        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0, QColor(46, 30, 22))
        grad.setColorAt(1, QColor(18, 14, 12))
        p.fillPath(bg, QBrush(grad))
        if self.isDown():
            p.fillPath(bg, QColor(255, 255, 255, 25))
        if self.edit_mode:
            pen = QPen(QColor(255, 255, 255, 220))
            pen.setWidth(3)
            pen.setStyle(_enum(Qt, "PenStyle", "DashLine"))
            p.setPen(pen)
            p.drawPath(bg)

        left = _enum(Qt, "AlignmentFlag", "AlignLeft") | _enum(Qt, "AlignmentFlag", "AlignVCenter")
        right = _enum(Qt, "AlignmentFlag", "AlignRight") | _enum(Qt, "AlignmentFlag", "AlignVCenter")
        white, dim = QColor("white"), QColor(255, 255, 255, 150)
        pad = max(8, int(min(w, h) * 0.08))
        x0, x1 = pad, w - pad
        lim = self.data.get("limits") or {}
        sess = claude_main_session(self.data)

        # Kopf: Stern + „Claude“, rechts der Zustand
        top_h = max(14, min(24, int(h * 0.15)))
        self._star(p, x0 + top_h / 2, pad + top_h / 2, top_h * 0.42)
        p.setFont(self._font(top_h * 0.82))
        p.setPen(white)
        p.drawText(QRect(int(x0 + top_h + 6), pad, w, top_h), left, "Claude")
        state = sess.get("state")
        st_txt = claude_state_text(sess)
        if st_txt:
            col = {"working": self.ORANGE, "waiting": QColor("#f59e0b"), "done": QColor("#22c55e")}.get(state, dim)
            tf = self._font(top_h * 0.66, True)
            fm = QFontMetrics(tf)
            room = int((x1 - x0) * 0.6)
            text = fm.elidedText(st_txt, ELIDE_RIGHT, room - top_h)
            tw = fm.horizontalAdvance(text) + top_h
            rect = QRect(x1 - tw, pad, tw, top_h)
            pill = QPainterPath()
            pill.addRoundedRect(rect.x(), rect.y(), rect.width(), rect.height(), top_h / 2, top_h / 2)
            fill = QColor(col)
            fill.setAlpha(55)
            p.fillPath(pill, fill)
            p.setFont(tf)
            p.setPen(col.lighter(130))
            p.drawText(rect, ALIGN_CENTER, text)

        # zwei Balken
        y = pad + top_h + max(4, int(h * 0.06))
        bottom = h - pad
        rows = [(k, lab, span) for k, lab, span in self.WINDOWS]
        row_h = (bottom - y) / len(rows) if rows else 0
        if not lim:
            p.setFont(self._font(max(11, h * 0.09), False))
            p.setPen(dim)
            p.drawText(QRect(x0, int(y), x1 - x0, int(bottom - y)), left | _enum(Qt, "TextFlag", "TextWordWrap"),
                       "Noch keine Daten – auf dem Mac claude/install-mac.sh ausführen")
            p.end()
            return
        lab_w = int(min(70, (x1 - x0) * 0.2))
        for i, (key, label, span) in enumerate(rows):
            wnd = lim.get(key)
            ry = y + i * row_h
            line_h = row_h * 0.46
            p.setFont(self._font(line_h * 0.78, True))
            p.setPen(dim)
            p.drawText(QRect(x0, int(ry), lab_w, int(line_h)), left, label)
            if not wnd:
                p.drawText(QRect(x0 + lab_w, int(ry), x1 - x0 - lab_w, int(line_h)), left, "–")
                continue
            pct = max(0.0, float(wnd.get("pct") or 0))
            reset = float(wnd.get("reset") or 0)
            col = self.level_color(pct)
            # 🔥: mehr verbraucht, als im Zeitfenster bisher „dran“ wäre
            elapsed = span - max(0.0, reset - time.time()) if reset else 0
            hot = elapsed > span * 0.1 and pct > 100 * elapsed / span * 1.15 and pct >= 20
            right_txt = f"{pct:.0f} %" + (" 🔥" if hot else "")
            pf = self._font(line_h * 0.86, True)
            p.setFont(pf)
            p.setPen(col.lighter(115))
            pw = QFontMetrics(pf).horizontalAdvance(right_txt) + 4
            p.drawText(QRect(x1 - pw, int(ry), pw, int(line_h)), right, right_txt)
            if reset:
                p.setFont(self._font(line_h * 0.66, False))
                p.setPen(dim)
                p.drawText(QRect(x0 + lab_w, int(ry), x1 - x0 - lab_w - pw - 6, int(line_h)), left,
                           f"↺ {_fmt_until(reset)}")
            # Balken
            by = ry + line_h + row_h * 0.08
            bh = max(6, row_h * 0.22)
            track = QPainterPath()
            track.addRoundedRect(x0, by, x1 - x0, bh, bh / 2, bh / 2)
            p.fillPath(track, QColor(255, 255, 255, 30))
            if pct > 0:
                fill = QPainterPath()
                fill.addRoundedRect(x0, by, max(bh, (x1 - x0) * min(1.0, pct / 100)), bh, bh / 2, bh / 2)
                p.fillPath(fill, col)
        p.end()


# ---------------------------------------------------------------------------
# Bildschirmtastatur
# ---------------------------------------------------------------------------

class Keyboard(QWidget):
    enter = pyqtSignal()

    ABC = [
        list("1234567890"),
        list("qwertzuiopü"),
        list("asdfghjklöä"),
        ["SHIFT"] + list("yxcvbnm") + ["BKSP"],
        ["SYM", "/", ":", "SPACE", ".", "-", "ENTER"],
    ]
    SYM = [
        list("1234567890"),
        list("-/:;()$&@\""),
        list("_=+*#%~|\\'"),
        list("[]{}<>!?,^") + ["BKSP"],
        ["ABC", "SPACE", ".", "ENTER"],
    ]
    LABELS = {"SHIFT": "⇧", "BKSP": "⌫", "SYM": "?123", "ABC": "ABC",
              "SPACE": "Leertaste", "ENTER": "↵"}
    STRETCH = {"SPACE": 8, "SHIFT": 3, "BKSP": 3, "SYM": 3, "ABC": 3, "ENTER": 3}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.target = None
        self.shift = False
        self.letter_buttons = []
        self.setStyleSheet(
            "QPushButton { background: #334155; font-size: 19px; padding: 0; border-radius: 8px; }"
            "QPushButton:pressed { background: #64748b; }"
            "QPushButton[special=\"true\"] { background: #1e293b; font-size: 17px; }"
        )
        self.pages = QStackedWidget(self)
        self.pages.addWidget(self._build(self.ABC, letters=True))
        self.pages.addWidget(self._build(self.SYM, letters=False))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.pages)

    def _build(self, rows, letters):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(2, 2, 2, 2)
        v.setSpacing(4)
        for row in rows:
            h = QHBoxLayout()
            h.setSpacing(4)
            for key in row:
                special = key in self.LABELS
                label = self.LABELS.get(key, key).replace("&", "&&")
                btn = QPushButton(label)
                btn.setFocusPolicy(NO_FOCUS)
                btn.setMinimumHeight(34)
                btn.setSizePolicy(EXPANDING, EXPANDING)
                if special:
                    btn.setProperty("special", True)
                if key == "BKSP":
                    btn.setAutoRepeat(True)
                    btn.setAutoRepeatDelay(400)
                    btn.setAutoRepeatInterval(70)
                btn.clicked.connect(lambda _=False, k=key: self._press(k))
                if letters and not special and key.isalpha():
                    self.letter_buttons.append((btn, key))
                h.addWidget(btn, self.STRETCH.get(key, 2))
            v.addLayout(h)
        return page

    def reset(self):
        self.pages.setCurrentIndex(0)
        self.set_shift(False)

    def set_shift(self, on):
        self.shift = on
        for btn, key in self.letter_buttons:
            btn.setText(key.upper() if on else key)

    def _press(self, key):
        if key == "SHIFT":
            self.set_shift(not self.shift)
            return
        if key == "SYM":
            self.pages.setCurrentIndex(1)
            return
        if key == "ABC":
            self.pages.setCurrentIndex(0)
            return
        if key == "ENTER":
            self.enter.emit()
            return
        if self.target is None:
            return
        if key == "BKSP":
            self.target.backspace()
            return
        ch = " " if key == "SPACE" else key
        if self.shift and ch.isalpha():
            ch = ch.upper()
            self.set_shift(False)
        self.target.insert(ch)


# ---------------------------------------------------------------------------
# Auswahl-Raster (für Symbole, Logos, Programme)
# ---------------------------------------------------------------------------

class ChoiceGrid(QScrollArea):
    """Scrollbares Raster aus Auswahlknöpfen. Wischen zum Scrollen."""
    chosen = pyqtSignal(object)

    def __init__(self, cell_w=96, cell_h=78, icon_size=40, parent=None):
        super().__init__(parent)
        self.cell_w, self.cell_h, self.icon_size = cell_w, cell_h, icon_size
        self.setWidgetResizable(True)
        self.setFrameShape(NO_FRAME)
        self.setHorizontalScrollBarPolicy(SCROLLBAR_OFF)
        self.inner = QWidget()
        self.grid = QGridLayout(self.inner)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6)
        self.grid.setAlignment(ALIGN_TOP_LEFT)
        self.setWidget(self.inner)
        QScroller.grabGesture(self.viewport(), SCROLL_GESTURE)
        self.items = []
        self.buttons = {}
        self.message = None
        self._cols = 0

    def set_message(self, text):
        self.items = []
        self.message = text
        self._rebuild()

    def set_items(self, items):
        """items: Liste von dicts mit key, label, emoji, image (Bildangabe)."""
        self.items = items
        self.message = None
        self.verticalScrollBar().setValue(0)
        self._rebuild()

    def set_image(self, key, image):
        btn = self.buttons.get(key)
        if btn is None or not image:
            return
        pm = image_pixmap(image, self.icon_size)
        if pm is not None:
            btn.setIcon(QIcon(pm))

    def _cols_for_width(self):
        width = self.viewport().width() or self.width()
        return max(1, (width + 6) // (self.cell_w + 6))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._cols_for_width() != self._cols:
            self._rebuild()

    def _rebuild(self):
        for btn in self.buttons.values():
            self.grid.removeWidget(btn)
            btn.hide()
            btn.deleteLater()
        self.buttons = {}
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._cols = cols = self._cols_for_width()

        if self.message is not None:
            lbl = plain_label(self.message, "color: #94a3b8; font-size: 16px; padding: 10px;")
            lbl.setWordWrap(True)
            self.grid.addWidget(lbl, 0, 0, 1, max(1, cols))
            return

        for i, it in enumerate(self.items):
            btn = QToolButton()
            btn.setFocusPolicy(NO_FOCUS)
            btn.setFixedSize(self.cell_w, self.cell_h)
            label = it.get("label") or ""
            if label:
                btn.setToolButtonStyle(TEXT_UNDER_ICON)
                btn.setText(btn.fontMetrics().elidedText(label, ELIDE_RIGHT, self.cell_w - 8))
                btn.setIconSize(QSize(self.icon_size, self.icon_size))
                pm = image_pixmap(it.get("image"), self.icon_size) if it.get("image") else None
                if pm is not None:
                    btn.setIcon(QIcon(pm))
            else:
                btn.setToolButtonStyle(TEXT_ONLY)
                btn.setText(it.get("emoji", ""))
                btn.setStyleSheet("font-size: 26px;")
            btn.clicked.connect(lambda _=False, k=it["key"]: self.chosen.emit(k))
            self.grid.addWidget(btn, i // cols, i % cols)
            self.buttons[it["key"]] = btn


class Panel(QFrame):
    """Auswahlfläche mit Reitern, liegt im Editor über den Eingabefeldern."""
    tab_changed = pyqtSignal(str)
    closed = pyqtSignal()

    def __init__(self, tabs, parent=None):
        super().__init__(parent)
        self.setObjectName("panel")
        self.setStyleSheet("#panel { background: #0f172a; border-bottom: 2px solid #334155; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 6)
        v.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(6)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.tab_btns = {}
        for key, label in tabs:
            btn = touch_button(label, 36)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, k=key: self.show_tab(k))
            self.group.addButton(btn)
            self.tab_btns[key] = btn
            head.addWidget(btn, 1)
        close = touch_button("✕", 36)
        close.setFixedWidth(52)
        close.clicked.connect(self.close_panel)
        head.addWidget(close)
        v.addLayout(head)
        self.stack = QStackedWidget()
        v.addWidget(self.stack, 1)
        self.pages = {}
        self.current = None
        self.hide()

    def close_panel(self):
        self.hide()
        self.closed.emit()

    def add_page(self, key, widget):
        self.pages[key] = widget
        self.stack.addWidget(widget)

    def show_tab(self, key):
        self.current = key
        self.tab_btns[key].setChecked(True)
        self.stack.setCurrentWidget(self.pages[key])
        self.tab_changed.emit(key)


# ---------------------------------------------------------------------------
# Editor (Button anlegen/bearbeiten)
# ---------------------------------------------------------------------------

class EditorPage(QWidget):
    saved = pyqtSignal(dict)
    delete_requested = pyqtSignal(str)
    move_requested = pyqtSignal(str, int)
    cancelled = pyqtSignal()

    def __init__(self, logos, parent=None):
        super().__init__(parent)
        self.logos = logos
        self.data = None
        self.icon = ICONS[0]
        self.image = ""
        self.color = COLORS[0]
        self.typ = "web"
        self.icon_chosen = False
        self.desktop_apps = None

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 6, 8, 4)
        root.setSpacing(6)

        # Zeile 1: Bild + Name + Vorlagen
        r1 = QHBoxLayout()
        self.icon_btn = touch_button("", 40, "font-size: 24px; padding: 0;")
        self.icon_btn.setFixedWidth(64)
        self.icon_btn.clicked.connect(self.open_symbols)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Name")
        self.name_edit.setFixedHeight(40)
        tpl_btn = touch_button("📋 Vorlagen", 40, "background: #7c3aed; font-weight: 600;")
        tpl_btn.clicked.connect(self.open_templates)
        r1.addWidget(self.icon_btn)
        r1.addWidget(self.name_edit, 1)
        r1.addWidget(tpl_btn)

        # Zeile 2: Typ und Größe
        r2 = QHBoxLayout()
        self.type_btn = touch_button("", 36, "font-weight: 600; background: #2563eb;")
        self.type_btn.clicked.connect(self.open_types)
        r2.addWidget(self.type_btn, 2)
        self.size = "1x1"
        self.size_btn = touch_button("", 36)
        self.size_btn.clicked.connect(self._cycle_size)
        r2.addWidget(self.size_btn, 1)
        self.confirm_cb = QCheckBox("Nachfragen")
        self.confirm_cb.setFocusPolicy(NO_FOCUS)
        r2.addWidget(self.confirm_cb)
        self.kiosk_cb = QCheckBox("Vollbild")
        self.kiosk_cb.setFocusPolicy(NO_FOCUS)
        r2.addWidget(self.kiosk_cb)
        self.extras = {}

        # Zeile 3: Ziel
        self.target_edit = QLineEdit()
        self.target_edit.setFixedHeight(40)

        # Zeile 4: Farben + Verschieben
        r4 = QHBoxLayout()
        r4.setSpacing(6)
        self.color_btns = {}
        for c in COLORS:
            btn = QPushButton()
            btn.setFocusPolicy(NO_FOCUS)
            btn.setCheckable(True)
            btn.setFixedSize(32, 32)
            btn.setStyleSheet(
                f"QPushButton {{ background: {c}; border-radius: 16px; border: 3px solid transparent; padding: 0; }}"
                f"QPushButton:checked {{ border: 3px solid white; }}"
            )
            btn.clicked.connect(lambda _=False, col=c: self.set_color(col))
            self.color_btns[c] = btn
            r4.addWidget(btn)
        r4.addStretch(1)
        self.left_btn = touch_button("◀", 32)
        self.right_btn = touch_button("▶", 32)
        for btn, delta in ((self.left_btn, -1), (self.right_btn, 1)):
            btn.setFixedWidth(48)
            btn.clicked.connect(lambda _=False, d=delta: self._move(d))
            r4.addWidget(btn)

        # Zeile 5: Aktionen
        r5 = QHBoxLayout()
        self.del_btn = touch_button("🗑 Löschen", 40, "background: #7f1d1d;")
        self.del_btn.clicked.connect(self._delete)
        cancel_btn = touch_button("Abbrechen", 40)
        cancel_btn.clicked.connect(self.cancelled.emit)
        save_btn = touch_button("💾 Speichern", 40, "background: #15803d; font-weight: 600;")
        save_btn.clicked.connect(self._save)
        r5.addWidget(self.del_btn)
        r5.addStretch(1)
        r5.addWidget(cancel_btn)
        r5.addWidget(save_btn)

        self.kb = Keyboard(self)
        self.kb.enter.connect(self._on_enter)

        root.addLayout(r1)
        root.addLayout(r2)
        root.addWidget(self.target_edit)
        root.addLayout(r4)
        root.addLayout(r5)
        root.addWidget(self.kb, 1)

        self._build_symbol_panel()
        self._build_template_panel()
        self.type_panel = Panel([("types", "Was soll der Button sein?")], self)
        self.type_grid = ChoiceGrid(150, 44, 0)
        self.type_grid.set_items([{"key": k, "label": label} for k, label in TYPES])
        self.type_grid.chosen.connect(self._choose_type)
        self.type_panel.add_page("types", self.type_grid)
        self.type_panel.closed.connect(self._panel_closed)
        self._panels = [self.sym_panel, self.tpl_panel, self.type_panel]

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(400)
        self._search_timer.timeout.connect(self._do_logo_search)
        self.logos.index_changed.connect(self._index_changed)

        QApplication.instance().focusChanged.connect(self._focus_changed)

    # -- Auswahlflächen aufbauen -------------------------------------------

    def _build_symbol_panel(self):
        self.sym_panel = Panel([("builtin", "⚪ Symbole"), ("logo", "🔍 Logo suchen"),
                                ("emoji", "😀 Emoji"), ("own", "🖼 Eigene")], self)
        self.builtin_grid = ChoiceGrid(60, 54, 36)
        self.builtin_grid.set_items([{"key": n, "label": " ", "image": f"builtin:{n}"}
                                     for n in builtin_icons()])
        self.builtin_grid.chosen.connect(self._choose_builtin)
        self.sym_panel.add_page("builtin", self.builtin_grid)
        self.emoji_grid = ChoiceGrid(52, 46)
        self.emoji_grid.set_items([{"key": e, "emoji": e} for e in ICONS])
        self.emoji_grid.chosen.connect(self._choose_emoji)
        self.sym_panel.add_page("emoji", self.emoji_grid)

        logo_page = QWidget()
        lv = QVBoxLayout(logo_page)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(6)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Name der App eintippen, z. B. jellyfin")
        self.search_edit.setFixedHeight(38)
        self.search_edit.textChanged.connect(lambda _t: self._search_timer.start())
        self.logo_grid = ChoiceGrid(96, 76, 40)
        self.logo_grid.chosen.connect(self._choose_logo)
        lv.addWidget(self.search_edit)
        lv.addWidget(self.logo_grid, 1)
        self.sym_panel.add_page("logo", logo_page)

        self.own_grid = ChoiceGrid(96, 76, 40)
        self.own_grid.chosen.connect(self._choose_own)
        self.sym_panel.add_page("own", self.own_grid)
        self.sym_panel.tab_changed.connect(self._symbol_tab)
        self.sym_panel.closed.connect(self._panel_closed)

    def _build_template_panel(self):
        self.tpl_panel = Panel([("widgets", "🧩 Widgets"), ("web", "⭐ Apps && Web-Dienste"),
                                ("pi", "🍓 Programme")], self)
        self.widget_grid = ChoiceGrid(120, 76, 40)
        self.widget_grid.chosen.connect(self._choose_widget)
        self.tpl_panel.add_page("widgets", self.widget_grid)
        self.web_grid = ChoiceGrid(104, 76, 40)
        self.web_grid.chosen.connect(self._choose_web_preset)
        self.tpl_panel.add_page("web", self.web_grid)
        self.app_grid = ChoiceGrid(104, 76, 40)
        self.app_grid.chosen.connect(self._choose_desktop_app)
        self.tpl_panel.add_page("pi", self.app_grid)
        self.tpl_panel.tab_changed.connect(self._template_tab)
        self.tpl_panel.closed.connect(self._panel_closed)

    def _panel_closed(self):
        self.name_edit.setFocus()
        self.kb.target = self.name_edit

    def _panel_geometry(self):
        return QRect(0, 0, self.width(), max(120, self.kb.geometry().top() - 2))

    def _show_panel(self, panel, tab):
        for p in self._panels:
            if p is not panel:
                p.hide()
        panel.setGeometry(self._panel_geometry())
        panel.show()
        panel.raise_()
        panel.show_tab(tab)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for p in getattr(self, "_panels", []):
            if p.isVisible():
                p.setGeometry(self._panel_geometry())

    # -- Symbole -----------------------------------------------------------

    def open_symbols(self):
        tab = "builtin"
        if self.image.startswith("logo-"):
            tab = "logo"
        elif not self.image and self.icon_chosen:
            tab = "emoji"
        self._show_panel(self.sym_panel, tab)

    def _choose_builtin(self, name):
        self.sym_panel.hide()
        self.kb.target = self.name_edit
        self._set_image(f"builtin:{name}")

    def _symbol_tab(self, key):
        if key == "logo":
            self.search_edit.setFocus()
            self.kb.target = self.search_edit
            if not self.search_edit.text():
                self.search_edit.setText(self.name_edit.text().strip())
            self._do_logo_search()
        elif key == "own":
            self._fill_own_images()

    def _index_changed(self, error):
        if self.sym_panel.isVisible() and self.sym_panel.current == "logo":
            if error:
                self.logo_grid.set_message(error)
            else:
                self._do_logo_search(load_index=False)

    def _do_logo_search(self, load_index=True):
        query = self.search_edit.text().strip()
        if not query:
            self.logo_grid.set_message("Tippe den Namen einer App ein, z. B. „portainer“.")
            return
        if not self.logos.names:
            self.logo_grid.set_message("Logo-Liste wird geladen …")
            if load_index:
                self.logos.ensure_index()
            return
        hits = self.logos.search(query)
        if not hits:
            self.logo_grid.set_message(f"Kein Logo für „{query}“ gefunden.")
            return
        self.logo_grid.set_items([{"key": s, "label": s, "image": logo_file(s)} for s in hits])
        grid = self.logo_grid
        for slug in hits:
            if not os.path.isfile(os.path.join(ICON_DIR, logo_file(slug))):
                self.logos.fetch(slug, lambda path, s=slug, g=grid: path and g.set_image(s, logo_file(s)))

    def _choose_logo(self, slug):
        self.sym_panel.hide()
        self.kb.target = self.name_edit

        def done(path, s=slug):
            if path:
                self._set_image(logo_file(s))
            else:
                self.window().toast("Logo konnte nicht geladen werden")
        self.logos.fetch(slug, done)

    def _fill_own_images(self):
        files = []
        if os.path.isdir(ICON_DIR):
            for name in sorted(os.listdir(ICON_DIR)):
                if name.startswith("logo-"):
                    continue
                if name.lower().endswith((".png", ".svg", ".jpg", ".jpeg", ".webp", ".xpm")):
                    files.append(name)
        if not files:
            self.own_grid.set_message(
                f"Noch keine eigenen Bilder. Kopiere PNG- oder SVG-Dateien nach\n{ICON_DIR}")
        else:
            self.own_grid.set_items([{"key": f, "label": os.path.splitext(f)[0], "image": f}
                                     for f in files])

    def _choose_own(self, name):
        self.sym_panel.hide()
        self.kb.target = self.name_edit
        self._set_image(name)

    def _choose_emoji(self, emoji):
        self.sym_panel.hide()
        self.kb.target = self.name_edit
        self.icon = emoji
        self.icon_chosen = True
        self._set_image("")

    def _set_image(self, image):
        self.image = image or ""
        self._update_icon_btn()

    def _update_icon_btn(self):
        pm = image_pixmap(self.image, 30) if self.image else None
        if pm is not None:
            self.icon_btn.setText("")
            self.icon_btn.setIcon(QIcon(pm))
            self.icon_btn.setIconSize(QSize(30, 30))
        else:
            self.icon_btn.setIcon(QIcon())
            self.icon_btn.setText(self.icon)

    # -- Vorlagen ----------------------------------------------------------

    def open_templates(self):
        self._show_panel(self.tpl_panel, "widgets" if not self.data else "web")

    WIDGET_PRESETS = [
        ("Uhr", "clock", "clock", "2x1", "#334155", ""),
        ("Pi-Status", "stats", "stats", "2x1", "#0f766e", "builtin:chip"),
        ("Wetter", "weather", "Rostock", "1x1", "#0369a1", ""),
        ("Docker", "docker", "", "1x1", "#1d4ed8", "logo-docker.png"),
        ("Tailscale", "tailscale", "tailscale", "1x1", "#334155", "logo-tailscale-light.png"),
        ("Portainer erreichbar?", "check", "http://IP-ADRESSE:9000", "1x1", "#15803d",
         "logo-portainer.png"),
        ("Proxmox erreichbar?", "check", "IP-ADRESSE:8006", "1x1", "#15803d", "logo-proxmox.png"),
        ("Pomodoro 25 min", "timer", "25", "1x1", "#be123c", "builtin:clock-outline"),
        ("Bambu Lab A1", "printer", "IP-ADRESSE SERIENNUMMER ZUGANGSCODE", "2x2", "#0f766e",
         "logo-bambu-lab.png"),
        ("EarnWatch", "earnwatch", "https://earnwatch.DEIN-TAILNET.ts.net SCHLÜSSEL", "2x1", "#15803d",
         "builtin:earnwatch"),
        ("Claude", "claude", "claude", "2x1", "#d97757", ""),
        ("Ruhemodus", "sleep", "sleep", "1x1", "#1e293b", ""),
    ]

    def _choose_widget(self, index):
        name, typ, target, size, color, image = self.WIDGET_PRESETS[index]
        self.tpl_panel.hide()
        self.name_edit.setText(name)
        self.set_type(typ)
        self.set_size(size)
        self.set_color(color)
        self.icon = {"clock": "🕒", "weather": "🌤️", "sleep": "🌙"}.get(typ, "⭐")
        self.icon_chosen = typ in ("clock", "weather", "sleep")
        self._set_image("")
        if image.startswith("logo-"):
            self.logos.fetch(image[5:-4], lambda path, img=image: path and self._set_image(img))
        elif image:
            self._set_image(image)
        if typ not in NO_TARGET_TYPES:
            self.target_edit.setText(target)
            self.target_edit.setFocus()
            self.kb.target = self.target_edit
            pos = target.find(IP_PLACEHOLDER)
            if pos >= 0:
                self.target_edit.setSelection(pos, len(IP_PLACEHOLDER))
                self.window().toast("Jetzt die IP-Adresse eintippen")
            if typ == "printer":
                self.target_edit.setSelection(0, len(target))
                self.window().toast("IP, Seriennummer und Zugangscode des Druckers eintragen")
            if typ == "earnwatch":
                self.target_edit.setSelection(0, len(target))
                self.window().toast("Tailscale-Adresse von EarnWatch und den Widget-Schlüssel (ew_…) eintragen")
        else:
            self.kb.target = self.name_edit

    def _template_tab(self, key):
        if key == "widgets":
            self.widget_grid.set_items([{"key": i, "label": p[0], "image": p[5] or "builtin:star"}
                                        for i, p in enumerate(self.WIDGET_PRESETS)])
            grid = self.widget_grid
            for i, p in enumerate(self.WIDGET_PRESETS):
                img = p[5]
                if img.startswith("logo-") and not os.path.isfile(os.path.join(ICON_DIR, img)):
                    self.logos.fetch(img[5:-4], lambda path, k=i, im=img, g=grid:
                                     path and g.set_image(k, im))
        elif key == "web":
            items = [{"key": i, "label": p[0],
                      "image": p[1] if p[1].startswith("builtin:") else logo_file(p[1])}
                     for i, p in enumerate(WEB_PRESETS)]
            self.web_grid.set_items(items)
            grid = self.web_grid
            for i, p in enumerate(WEB_PRESETS):
                slug = p[1]
                if slug.startswith("builtin:"):
                    continue
                if not os.path.isfile(os.path.join(ICON_DIR, logo_file(slug))):
                    self.logos.fetch(slug, lambda path, k=i, s=slug, g=grid:
                                     path and g.set_image(k, logo_file(s)))
        elif key == "pi":
            if self.desktop_apps is None:
                apps = [{"name": "Spotify Webplayer", "target": SPOTIFY_CMD, "image": logo_file("spotify")}]
                apps += [a for a in scan_desktop_apps() if a["name"].lower() != "spotify"]
                names = self.logos.names
                for a in apps:
                    if a["image"].startswith("logo-") or image_pixmap(a["image"], 40) is None:
                        if not a["image"].startswith("logo-"):
                            a["image"] = auto_image({"type": "app", "name": a["name"],
                                                     "target": a["target"]}, names)
                self.desktop_apps = apps
                if not names:
                    self.logos.ensure_index()
            for i, a in enumerate(self.desktop_apps):
                if a["image"].startswith("logo-") and not os.path.isfile(image_path(a["image"])):
                    slug = a["image"][5:-4]
                    self.logos.fetch(slug, lambda path, k=i, img=a["image"], g=self.app_grid:
                                     path and g.set_image(k, img))
            if not self.desktop_apps:
                self.app_grid.set_message("Keine installierten Programme gefunden.")
            else:
                self.app_grid.set_items([{"key": i, "label": a["name"], "image": a["image"]}
                                         for i, a in enumerate(self.desktop_apps)])

    def _choose_web_preset(self, index):
        name, slug, url, color = WEB_PRESETS[index][:4]
        typ = WEB_PRESETS[index][4] if len(WEB_PRESETS[index]) > 4 else "web"
        self.extras = dict(WEB_PRESETS[index][5]) if len(WEB_PRESETS[index]) > 5 else {}
        self.tpl_panel.hide()
        self.name_edit.setText(name)
        self.set_type(typ)
        self.kiosk_cb.setChecked(bool(self.extras.get("kiosk")))
        if self.extras.get("size"):
            self.set_size(self.extras["size"])
        if slug.startswith("builtin:"):
            self.set_color(color)
            self.icon = "🌐"
            self._set_image(slug)
            self.target_edit.setText(url)
            self.kb.target = self.name_edit
            return
        if typ == "spotify":
            self.set_color(color)
            self._set_image("")
            self.logos.fetch(slug, lambda path, s=slug: path and self._set_image(logo_file(s)))
            self.kb.target = self.name_edit
            return
        self.set_color(color)
        self.icon = "🌐" if typ == "web" else "🚀"
        self._set_image("")
        self.logos.fetch(slug, lambda path, s=slug: path and self._set_image(logo_file(s)))
        self.target_edit.setText(url)
        self.target_edit.setFocus()
        self.kb.target = self.target_edit
        pos = url.find(IP_PLACEHOLDER)
        if pos >= 0:
            self.target_edit.setSelection(pos, len(IP_PLACEHOLDER))
            self.window().toast("Jetzt die IP-Adresse eintippen")

    def _choose_desktop_app(self, index):
        app = self.desktop_apps[index]
        self.tpl_panel.hide()
        self.name_edit.setText(app["name"])
        self.set_type("app")
        self.target_edit.setText(app["target"])
        self.icon = "🚀"
        self.set_color("#1db954" if app["name"].startswith("Spotify") else self.color)
        self._set_image(app["image"])
        self.kb.target = self.name_edit

    # -- Laden/Anzeigen ----------------------------------------------------

    def load(self, data):
        self.data = dict(data) if data else None
        d = data or {"name": "", "icon": "⭐", "image": "", "color": COLORS[0],
                     "type": "web", "target": "", "confirm": False, "size": "1x1"}
        self.name_edit.setText(d.get("name", ""))
        self.target_edit.setText(d.get("target", ""))
        self.icon = d.get("icon") or "⭐"
        self.icon_chosen = bool(data) and not d.get("image")
        self._set_image(d.get("image") or "")
        self.set_color(d.get("color") or COLORS[0])
        self.set_type(d.get("type") or "web")
        self.confirm_cb.setChecked(bool(d.get("confirm")))
        self.kiosk_cb.setChecked(bool(d.get("kiosk")))
        self.extras = {}
        existing = data is not None
        self.del_btn.setVisible(existing)
        self.left_btn.setVisible(existing)
        self.right_btn.setVisible(existing)
        for p in self._panels:
            p.hide()
        self.search_edit.clear()
        self.set_size(d.get("size") or "1x1")
        self.kb.reset()
        self.kb.target = self.name_edit

    def focus_name(self):
        self.name_edit.setFocus()
        self.name_edit.end(False)
        self.kb.target = self.name_edit

    def _focus_changed(self, _old, new):
        if new in (self.name_edit, self.target_edit, self.search_edit):
            self.kb.target = new

    # -- Felder ------------------------------------------------------------

    def set_color(self, color):
        self.color = color
        for c, btn in self.color_btns.items():
            btn.setChecked(c == color)

    def open_types(self):
        self._show_panel(self.type_panel, "types")

    def _choose_type(self, typ):
        self.type_panel.hide()
        old = self.typ
        self.set_type(typ)
        if typ in WIDGET_TYPES and old != typ:
            name = self.name_edit.text().strip()
            if not name or name in {TYPE_NAMES[t][2:].strip() for t in WIDGET_TYPES}:
                self.name_edit.setText(TYPE_NAMES[typ].split(" ", 1)[1])
            if typ == "weather" and not self.target_edit.text().strip():
                self.target_edit.setText("Rostock")
            if typ in ("stats", "clock") and self.size == "1x1":
                self.set_size("2x1")
        self.kb.target = self.target_edit if typ not in NO_TARGET_TYPES else self.name_edit

    def set_size(self, size):
        self.size = size if size in SIZES else "1x1"
        self.size_btn.setText("Größe " + self.size.replace("x", "×"))

    def _cycle_size(self):
        self.set_size(SIZES[(SIZES.index(self.size) + 1) % len(SIZES)] if self.size in SIZES else "1x1")

    def set_type(self, typ):
        if typ not in TYPE_NAMES:
            typ = "web"
        self.typ = typ
        self.type_btn.setText("Typ: " + TYPE_NAMES[typ] + "  ▾")
        self.confirm_cb.setVisible(typ == "cmd")
        self.kiosk_cb.setVisible(typ in ("web", "check"))
        self.target_edit.setPlaceholderText(PLACEHOLDERS[typ])
        self.target_edit.setEnabled(typ not in NO_TARGET_TYPES)
        if typ in NO_TARGET_TYPES:
            self.target_edit.setText("")

    # -- Aktionen ----------------------------------------------------------

    def _on_enter(self):
        if self.kb.target is self.search_edit:
            self._search_timer.stop()
            self._do_logo_search()
        elif self.kb.target is self.name_edit:
            self.target_edit.setFocus()
            self.kb.target = self.target_edit
        else:
            self._save()

    def _save(self):
        name = self.name_edit.text().strip()
        target = self.target_edit.text().strip()
        if self.typ in NO_TARGET_TYPES:
            target = self.typ
        if self.typ == "timer":
            try:
                minutes = float(target.replace(",", "."))
            except ValueError:
                minutes = 0
            if not 0 < minutes <= 1440:
                self.window().toast("Beim Timer bitte die Minuten eintragen, z. B. 25")
                return
        if self.typ == "docker" and target and not target.startswith(("ssh://", "tcp://", "unix://")):
            self.window().toast("Docker-Ziel: leer lassen oder z. B. ssh://pi@192.168.2.147")
            return
        if self.typ == "printer" and not parse_printer_target(target):
            self.window().toast("Drucker: „IP Seriennummer Zugangscode“ (IP aus dem Heimnetz) eintragen")
            return
        if self.typ == "earnwatch" and IP_PLACEHOLDER not in target and not parse_earnwatch_target(target):
            self.window().toast("EarnWatch: „Adresse Schlüssel“ eintragen – Adresse aus dem Heimnetz "
                                "oder Tailscale, Schlüssel beginnt mit ew_")
            return
        if self.typ == "docker" and not target:
            target = ""
        elif not name or not target:
            self.window().toast("Bitte Name und Ziel ausfüllen")
            return
        if IP_PLACEHOLDER in target:
            self.window().toast("Bitte die IP-Adresse eintragen")
            return
        if self.typ == "web":
            target = normalize_url(target)
        if not self.image and not self.icon_chosen:
            self.image = auto_image({"type": self.typ, "name": name, "target": target},
                                    self.logos.names)
            if self.image.startswith("logo-"):
                self.logos.fetch(self.image[5:-4], lambda path: path and
                                 self.window().home.schedule_rebuild())
        out = dict(self.data or {})
        out.update(
            id=out.get("id") or new_id(),
            name=name,
            icon=self.icon,
            image=self.image,
            color=self.color,
            type=self.typ,
            target=target,
            confirm=self.confirm_cb.isChecked() if self.typ == "cmd" else False,
            size=self.size,
            kiosk=self.kiosk_cb.isChecked() if self.typ in ("web", "check") else False,
        )
        out.update({k: v for k, v in self.extras.items() if k == "zoom"})
        self.saved.emit(out)

    def _delete(self):
        if self.data:
            self.delete_requested.emit(self.data["id"])

    def _move(self, delta):
        if self.data:
            self.move_requested.emit(self.data["id"], delta)


# ---------------------------------------------------------------------------
# Musik-Leiste (Spotify & Co. über MPRIS/playerctl)
# ---------------------------------------------------------------------------

class MediaWatcher(QObject):
    """Hört mit „playerctl --follow“ mit, was gerade läuft – ohne ständiges Abfragen."""
    changed = pyqtSignal(str, str, str)  # Status, Interpret, Titel ("" = nichts läuft)
    details = pyqtSignal(dict)           # alles: Status, Titel, Interpret, Album, Cover, Länge, Player

    SEP = "\x1f"
    FIELDS = ["status", "artist", "title", "album", "artUrl", "length", "player"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc = None
        self.available = True
        self._buf = b""
        self._restart = QTimer(self)
        self._restart.setSingleShot(True)
        self._restart.setInterval(5000)
        self._restart.timeout.connect(self.start)

    def start(self):
        if not self.available or self.proc is not None:
            return
        proc = QProcess(self)
        proc.readyReadStandardOutput.connect(self._read)
        proc.errorOccurred.connect(self._error)
        proc.finished.connect(self._finished)
        fmt = self.SEP.join(["{{status}}", "{{artist}}", "{{title}}", "{{album}}",
                             "{{mpris:artUrl}}", "{{mpris:length}}", "{{playerName}}"])
        proc.start("playerctl", [f"--player={MEDIA_PLAYERS}", "--follow", "metadata", "--format", fmt])
        self.proc = proc

    def _read(self):
        if self.proc is None:
            return
        self._buf += bytes(self.proc.readAllStandardOutput())
        if len(self._buf) > 1_000_000:
            self._buf = b""
        *lines, self._buf = self._buf.split(b"\n")
        if not lines:
            return
        parts = lines[-1].decode("utf-8", errors="replace").split(self.SEP)
        parts += [""] * (len(self.FIELDS) - len(parts))
        info = dict(zip(self.FIELDS, parts))
        if not (info["artist"] or info["title"]):
            self.changed.emit("", "", "")
            self.details.emit({})
            return
        self.changed.emit(info["status"], info["artist"], info["title"])
        self.details.emit(info)

    def _error(self, err):
        if err == FAILED_TO_START:
            self.available = False  # playerctl ist nicht installiert
            self.proc = None

    def _finished(self, *_args):
        if self.proc is not None:
            self.proc.deleteLater()
            self.proc = None
        if self.available:
            self._restart.start()

    def stop(self):
        self.available = False
        if self.proc is not None:
            self.proc.kill()
            self.proc.waitForFinished(500)

    @staticmethod
    def command(action):
        QProcess.startDetached("playerctl", [f"--player={MEDIA_PLAYERS}", action])


class MediaBar(QFrame):
    action = pyqtSignal(str)
    media_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("mediabar")
        self.setStyleSheet("#mediabar { background: #1e293b; border-radius: 12px; }")
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 2, 4, 2)
        h.setSpacing(6)
        self.label = plain_label("", "font-size: 16px;")
        h.addWidget(self.label, 1)
        self.play_btn = None
        for text, action in (("⏮", "previous"), ("⏯", "play-pause"), ("⏭", "next")):
            btn = touch_button(text, 40, "font-size: 20px; background: #334155; padding: 0;")
            btn.setFixedWidth(56)
            btn.clicked.connect(lambda _=False, a=action: self.action.emit(a))
            h.addWidget(btn)
            if action == "play-pause":
                self.play_btn = btn
        self._text = ""
        self.has_media = False
        self.hide()

    def update_media(self, status, artist, title):
        had = self.has_media
        self.has_media = bool(artist or title)
        if self.has_media:
            text = " – ".join(x for x in (artist, title) if x)
            self._text = ("🎵 " if status == "Playing" else "⏸ ") + text
            self.play_btn.setText("⏸" if status == "Playing" else "▶")
            self._elide()
        if had != self.has_media:
            self.media_changed.emit(self.has_media)

    def _elide(self):
        width = max(50, self.label.width())
        self.label.setText(self.label.fontMetrics().elidedText(self._text, ELIDE_RIGHT, width))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()


# ---------------------------------------------------------------------------
# Dashboard im PhoneBox-Stil (Seite 1 der Startseite)
# ---------------------------------------------------------------------------

class HoldButton(QPushButton):
    """Flächiger Knopf mit Antippen und langem Drücken."""
    tapped = pyqtSignal()
    held = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(NO_FOCUS)
        self.setStyleSheet("QPushButton { background: transparent; border: none; text-align: left; }"
                           "QPushButton:pressed { background: rgba(255,255,255,18); border-radius: 14px; }")
        self._held = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(650)
        self._timer.timeout.connect(self._on_hold)
        self.pressed.connect(lambda: (setattr(self, "_held", False), self._timer.start()))
        self.released.connect(self._timer.stop)
        self.clicked.connect(lambda: (self._timer.stop(), (not self._held) and self.tapped.emit()))

    def _on_hold(self):
        if self.isDown():
            self._held = True
            self.setDown(False)
            self.held.emit()


class Sparkline(QWidget):
    """Kleine Verlaufskurve mit weicher Füllung."""

    def __init__(self, color, fixed_max=None, parent=None):
        super().__init__(parent)
        self.color = QColor(color)
        self.fixed_max = fixed_max
        self.values = []
        self.setAttribute(WA_MOUSE_TRANSPARENT, True)

    def set_values(self, values):
        self.values = list(values)[-60:]
        self.update()

    def paintEvent(self, _event):
        if len(self.values) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(ANTIALIAS)
        w, h = self.width(), self.height()
        top = self.fixed_max or max(max(self.values), 1e-6) * 1.15
        n = len(self.values)
        path = QPainterPath()
        for i, v in enumerate(self.values):
            x = w * i / (n - 1)
            y = h - (h - 2) * max(0.0, min(1.0, v / top)) - 1
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        fill = QPainterPath(path)
        fill.lineTo(w, h)
        fill.lineTo(0, h)
        fill.closeSubpath()
        grad = QLinearGradient(0, 0, 0, h)
        c1 = QColor(self.color)
        c1.setAlpha(110)
        c2 = QColor(self.color)
        c2.setAlpha(0)
        grad.setColorAt(0, c1)
        grad.setColorAt(1, c2)
        p.fillPath(fill, QBrush(grad))
        pen = QPen(self.color)
        pen.setWidthF(1.6)
        p.setPen(pen)
        p.drawPath(path)
        p.end()


class StatTile(QFrame):
    """Kachel wie bei PhoneBox: Titel, großer Wert, Zusatzzeile, Verlaufskurve."""

    def __init__(self, title, color, fixed_max=100, parent=None):
        super().__init__(parent)
        self.setObjectName("stat")
        self.setStyleSheet("#stat { background: rgba(30,41,59,150); border: 1px solid rgba(255,255,255,18);"
                           " border-radius: 16px; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 8, 12, 0)
        v.setSpacing(0)
        self.title = plain_label(title, f"font-size: 12px; font-weight: 800; letter-spacing: 2px; color: {color};")
        self.value = QLabel()
        self.value.setTextFormat(_enum(Qt, "TextFormat", "RichText"))
        self.sub = plain_label("", "font-size: 12px; color: #cbd5e1;")
        self.spark = Sparkline(color, fixed_max)
        self.spark.setMinimumHeight(18)
        v.addWidget(self.title)
        v.addWidget(self.value)
        v.addWidget(self.sub)
        v.addWidget(self.spark, 1)

    def set(self, value, unit="", sub=""):
        size = max(20, min(40, int(self.height() * 0.30))) if self.height() > 0 else 30
        self.value.setText(f"<span style='font-size:{size}px; font-weight:700; color:white'>{value}</span>"
                           f"<span style='font-size:{int(size * 0.5)}px; color:#e2e8f0'> {unit}</span>")
        self.sub.setText(sub)


class BarRow(QWidget):
    """Zeile mit Name, Wert und schmalem Balken (Arbeitsspeicher-Karte)."""

    def __init__(self, name, color, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        h = QHBoxLayout()
        self.name = plain_label(name, "font-size: 13px; color: #e2e8f0;")
        self.val = plain_label("", "font-size: 13px; color: #cbd5e1;")
        self.val.setAlignment(_enum(Qt, "AlignmentFlag", "AlignRight") | _enum(Qt, "AlignmentFlag", "AlignVCenter"))
        reserve_width(self.val, "100 % · 88.8 / 88 GB")
        h.addWidget(self.name)
        h.addStretch(1)
        h.addWidget(self.val)
        v.addLayout(h)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 1000)
        self.bar.setFixedHeight(5)
        self.bar.setStyleSheet("QProgressBar { background: rgba(255,255,255,30); border: none; border-radius: 2px; }"
                               f"QProgressBar::chunk {{ background: {color}; border-radius: 2px; }}")
        v.addWidget(self.bar)

    def set(self, fraction, text):
        self.bar.setValue(int(max(0.0, min(1.0, fraction or 0.0)) * 1000))
        self.val.setText(text)


class CoverArt(QWidget):
    """Albumcover mit runden Ecken (oder ♪ auf Farbverlauf)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pm = None
        self.accent = QColor("#14b8a6")

    def set_pixmap(self, pm, accent):
        self.pm = pm
        self.accent = accent
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(ANTIALIAS)
        side = min(self.width(), self.height())
        x = (self.width() - side) / 2
        y = (self.height() - side) / 2
        path = QPainterPath()
        path.addRoundedRect(x, y, side, side, side * 0.07, side * 0.07)
        p.setClipPath(path)
        if self.pm is not None and not self.pm.isNull():
            key = (int(side), self.pm.cacheKey())
            if getattr(self, "_scaled_key", None) != key:
                self._scaled = self.pm.scaled(int(side), int(side), KEEP_ASPECT_EXPAND, SMOOTH)
                self._scaled_key = key
            p.drawPixmap(int(x), int(y), self._scaled)
        else:
            grad = QLinearGradient(x, y, x + side, y + side)
            grad.setColorAt(0, QColor("#2dd4bf"))
            grad.setColorAt(1, QColor("#0f766e"))
            p.fillPath(path, QBrush(grad))
            p.setPen(QColor("white"))
            font = p.font()
            font.setPixelSize(int(side * 0.16))
            p.setFont(font)
            p.drawText(int(x), int(y), int(side), int(side), int(_ival(ALIGN_CENTER)), "♪")
        p.end()


def fit_lines(label, text, sizes, max_lines, bold=True):
    """Text in höchstens max_lines Zeilen bringen: erst kleinere Schrift, dann mit „…“ kürzen."""
    width = label.width() if label.width() > 40 else 220
    chosen = None
    for size in sizes:
        font = QFont(label.font())
        font.setPixelSize(size)
        font.setBold(bold)
        fm = QFontMetrics(font)
        lines, rest = [], text.split()
        while rest and len(lines) < max_lines:
            line = rest.pop(0)
            while rest and fm.horizontalAdvance(line + " " + rest[0]) <= width:
                line += " " + rest.pop(0)
            lines.append(line)
        cut = bool(rest) or any(fm.horizontalAdvance(x) > width for x in lines)
        chosen = (size, fm, lines, rest, cut)
        if not cut:
            break
    size, fm, lines, rest, cut = chosen
    if cut and lines:
        last = " ".join([lines[-1]] + rest)
        lines[-1] = fm.elidedText(last, _enum(Qt, "TextElideMode", "ElideRight"), width)
        lines = [fm.elidedText(x, _enum(Qt, "TextElideMode", "ElideRight"), width) for x in lines]
    return size, "\n".join(lines)


def cover_accent(pm, fallback="#14b8a6"):
    """Leuchtende Akzentfarbe aus einem Cover (Durchschnittsfarbe, kräftiger gemacht)."""
    if pm is None or pm.isNull():
        return QColor(fallback)
    avg = pm.scaled(1, 1, _enum(Qt, "AspectRatioMode", "IgnoreAspectRatio"), SMOOTH).toImage().pixelColor(0, 0)
    h, s, v, _a = avg.getHsv()
    return QColor.fromHsv(max(0, h), min(255, max(90, s)), min(255, max(150, v)))


class PlaylistCard(QAbstractButton):
    """Eine Playlist: Cover mit runden Ecken, Name, Anzahl Titel. Grüner Rand = läuft gerade."""

    def __init__(self, item, w, h, parent=None):
        super().__init__(parent)
        self.item = item
        self.pm = None
        self.current = False
        self.setFixedSize(w, h)
        self.setFocusPolicy(NO_FOCUS)

    def set_pixmap(self, pm):
        self.pm = pm
        self.update()

    def set_current(self, on):
        if on != self.current:
            self.current = on
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(ANTIALIAS)
        w, h = self.width(), self.height()
        side = w - 8
        x, y = 4, 4
        path = QPainterPath()
        path.addRoundedRect(x, y, side, side, 10, 10)
        p.save()
        p.setClipPath(path)
        if self.item.get("liked"):
            grad = QLinearGradient(x, y, x + side, y + side)
            grad.setColorAt(0, QColor("#4c1d95"))
            grad.setColorAt(0.55, QColor("#6d5dd3"))
            grad.setColorAt(1, QColor("#c7d2fe"))
            p.fillPath(path, QBrush(grad))
            heart = QPainterPath()
            cx, cy, r = x + side / 2, y + side / 2 + side * 0.04, side * 0.2
            heart.moveTo(cx, cy + r * 1.05)
            heart.cubicTo(cx - r * 2.1, cy - r * 0.2, cx - r * 0.9, cy - r * 1.75, cx, cy - r * 0.55)
            heart.cubicTo(cx + r * 0.9, cy - r * 1.75, cx + r * 2.1, cy - r * 0.2, cx, cy + r * 1.05)
            p.fillPath(heart, QColor("white"))
        elif self.pm is not None and not self.pm.isNull():
            key = (side, self.pm.cacheKey())
            if getattr(self, "_scaled_key", None) != key:
                self._scaled = self.pm.scaled(side, side, KEEP_ASPECT_EXPAND, SMOOTH)
                self._scaled_key = key
            p.drawPixmap(x, y, self._scaled)
        else:
            grad = QLinearGradient(x, y, x + side, y + side)
            grad.setColorAt(0, QColor("#1db954"))
            grad.setColorAt(1, QColor("#0f3d22"))
            p.fillPath(path, QBrush(grad))
            p.setPen(QColor(255, 255, 255, 220))
            f = QFont(self.font())
            f.setPixelSize(int(side * 0.36))
            p.setFont(f)
            p.drawText(x, y, side, side, int(_ival(ALIGN_CENTER)), "♫")
        if self.isDown():
            p.fillPath(path, QColor(0, 0, 0, 90))
        p.restore()
        if self.current:
            pen = QPen(QColor("#1db954"))
            pen.setWidthF(3)
            p.setPen(pen)
            p.setBrush(QBrush())
            p.drawRoundedRect(x + 1, y + 1, side - 2, side - 2, 10, 10)
            badge = QPainterPath()
            r = max(10, side * 0.13)
            badge.addEllipse(x + side - r * 2 - 4, y + side - r * 2 - 4, r * 2, r * 2)
            p.fillPath(badge, QColor("#1db954"))
            p.setPen(QColor("black"))
            f = QFont(self.font())
            f.setPixelSize(int(r))
            p.setFont(f)
            p.drawText(int(x + side - r * 2 - 4), int(y + side - r * 2 - 4), int(r * 2), int(r * 2),
                       int(_ival(ALIGN_CENTER)), "▶")
        name = str(self.item.get("name") or "")
        f = QFont(self.font())
        f.setBold(True)
        for px in (13, 12, 11):
            f.setPixelSize(px)
            if QFontMetrics(f).horizontalAdvance(name) <= side:
                break
        p.setFont(f)
        p.setPen(QColor("#1db954") if self.current else QColor("white"))
        fm = QFontMetrics(f)
        ty = y + side + 4
        p.drawText(x, ty, side, 18, int(_ival(_enum(Qt, "AlignmentFlag", "AlignLeft"))),
                   fm.elidedText(name, ELIDE_RIGHT, side))
        total = self.item.get("total")
        if total is not None and h - (ty + 18) >= 12:
            f2 = QFont(self.font())
            f2.setPixelSize(11)
            p.setFont(f2)
            p.setPen(QColor(255, 255, 255, 150))
            p.drawText(x, ty + 17, side, 15, int(_ival(_enum(Qt, "AlignmentFlag", "AlignLeft"))),
                       f"{total} Titel")
        p.end()


class TrackRow(QAbstractButton):
    """Ein Song in der Liste: Nummer/Cover, Titel, Interpret, Länge. Grün = läuft gerade."""

    def __init__(self, num, track, parent=None):
        super().__init__(parent)
        self.num, self.track = num, track
        self.pm = None
        self.current = False
        self.setFixedHeight(52)
        self.setFocusPolicy(NO_FOCUS)

    def set_pixmap(self, pm):
        self.pm = pm
        self.update()

    def set_current(self, on):
        if on != self.current:
            self.current = on
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(ANTIALIAS)
        w, h = self.width(), self.height()
        if self.isDown():
            p.fillRect(self.rect(), QColor(255, 255, 255, 30))
        left = _enum(Qt, "AlignmentFlag", "AlignLeft") | _enum(Qt, "AlignmentFlag", "AlignVCenter")
        right = _enum(Qt, "AlignmentFlag", "AlignRight") | _enum(Qt, "AlignmentFlag", "AlignVCenter")
        green, white, dim = QColor("#1db954"), QColor("white"), QColor(255, 255, 255, 150)
        f = QFont(self.font())
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(green if self.current else dim)
        p.drawText(QRect(0, 0, 30, h), ALIGN_CENTER, "▶" if self.current else str(self.num))
        x = 36
        side = h - 12
        if self.pm is not None and not self.pm.isNull():
            path = QPainterPath()
            path.addRoundedRect(x, 6, side, side, 6, 6)
            p.save()
            p.setClipPath(path)
            key = (side, self.pm.cacheKey())
            if getattr(self, "_scaled_key", None) != key:
                self._scaled = self.pm.scaled(side, side, KEEP_ASPECT_EXPAND, SMOOTH)
                self._scaled_key = key
            p.drawPixmap(x, 6, self._scaled)
            p.restore()
        x += side + 10
        dur = _fmt_ms(self.track.get("duration") or 0)
        f.setPixelSize(13)
        p.setFont(f)
        dw = QFontMetrics(f).horizontalAdvance(dur) + 6
        p.setPen(dim)
        p.drawText(QRect(w - dw - 8, 0, dw, h), right, dur)
        tw = w - x - dw - 16
        fb = QFont(self.font())
        fb.setPixelSize(15)
        fb.setBold(True)
        p.setFont(fb)
        p.setPen(green if self.current else white)
        p.drawText(QRect(x, 6, tw, 22), left, QFontMetrics(fb).elidedText(self.track.get("name", ""), ELIDE_RIGHT, tw))
        p.setFont(f)
        p.setPen(dim)
        p.drawText(QRect(x, 27, tw, 18), left, QFontMetrics(f).elidedText(self.track.get("artist", ""), ELIDE_RIGHT, tw))
        p.setPen(QColor(255, 255, 255, 18))
        p.drawLine(36, h - 1, w - 8, h - 1)
        p.end()


class PlaylistShelf(QFrame):
    """Aufklappbare Playlist-Ablage: Kopfzeile mit Zuklappen, darunter scrollbares Raster."""
    chosen = pyqtSignal(str)                 # ganze Playlist abspielen
    shuffle_chosen = pyqtSignal(str)         # Playlist zufällig abspielen
    track_chosen = pyqtSignal(str, str)      # Playlist ab diesem Song abspielen
    close_requested = pyqtSignal()

    def __init__(self, cell_w=104, parent=None):
        super().__init__(parent)
        self.setObjectName("plshelf")
        self.track_loader = None             # z. B. SpotifyClient.load_playlist_items
        self.open_uri = ""
        self.current_track = ""
        self.rows = []
        self.cell_w = cell_w
        self.items = []
        self.cards = {}
        self.current = ""
        self._cols = 0
        self.images = ImageLoader(self)
        self.pixmaps = {}
        self.anim = QPropertyAnimation(self, b"geometry", self)       # Weg ohne Bilder
        self.anim.setDuration(240)
        self.anim.setEasingCurve(_enum(QEasingCurve, "Type", "OutCubic"))
        self._closing = False
        self.anim.finished.connect(self._anim_done)
        self.layer = None            # Übergang beim Auf-/Zuklappen (liegt im selben Eltern-Widget)
        self.view_layer = None       # Übergang zwischen Playlists und Songliste
        self.set_tint(QColor("#14b8a6"))

        v = QVBoxLayout(self)
        v.setContentsMargins(12, 8, 8, 8)
        v.setSpacing(6)
        head = QHBoxLayout()
        self.title = plain_label("♫  Meine Playlists", "font-size: 17px; font-weight: 800; color: white;")
        self.count = plain_label("", "font-size: 13px; color: rgba(255,255,255,150);")
        head.addWidget(self.title)
        head.addWidget(self.count)
        head.addStretch(1)
        close = touch_button("▾ Zuklappen", 34, "font-size: 14px; padding: 0 12px; border-radius: 17px;"
                             " background: rgba(255,255,255,30); color: white;")
        close.clicked.connect(self.close_requested.emit)
        head.addWidget(close)
        v.addLayout(head)
        self.views = QStackedWidget()
        v.addWidget(self.views, 1)
        grid_view = QWidget()
        gv = QVBoxLayout(grid_view)
        gv.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(NO_FRAME)
        self.scroll.setHorizontalScrollBarPolicy(SCROLLBAR_OFF)
        self.scroll.setVerticalScrollBarPolicy(SCROLLBAR_OFF)    # gescrollt wird mit dem Finger
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.inner = QWidget()
        self.grid = QGridLayout(self.inner)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(4)
        self.grid.setAlignment(ALIGN_TOP_LEFT)
        self.scroll.setWidget(self.inner)
        QScroller.grabGesture(self.scroll.viewport(), SCROLL_GESTURE)
        gv.addWidget(self.scroll, 1)
        self.views.addWidget(grid_view)

        # Songliste einer Playlist
        track_view = QWidget()
        tv = QVBoxLayout(track_view)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(6)
        bar = QHBoxLayout()
        pill = ("font-size: 14px; font-weight: 700; padding: 0 12px; border-radius: 17px;"
                " background: rgba(255,255,255,30); color: white;")
        back = touch_button("‹ Zurück", 34, pill)
        back.clicked.connect(self.show_grid)
        self.tv_title = plain_label("", "font-size: 16px; font-weight: 800; color: white;")
        self.tv_title.setMinimumWidth(10)
        play_all = touch_button("▶ Alle", 34, "font-size: 14px; font-weight: 800; padding: 0 14px;"
                                " border-radius: 17px; background: #1db954; color: black;")
        play_all.clicked.connect(lambda: self.chosen.emit(self.open_uri))
        shuffle = touch_button("🔀", 34, pill)
        shuffle.setFixedWidth(46)
        shuffle.clicked.connect(lambda: self.shuffle_chosen.emit(self.open_uri))
        bar.addWidget(back)
        bar.addWidget(self.tv_title, 1)
        bar.addWidget(shuffle)
        bar.addWidget(play_all)
        tv.addLayout(bar)
        self.track_scroll = QScrollArea()
        self.track_scroll.setWidgetResizable(True)
        self.track_scroll.setFrameShape(NO_FRAME)
        self.track_scroll.setHorizontalScrollBarPolicy(SCROLLBAR_OFF)
        self.track_scroll.setVerticalScrollBarPolicy(SCROLLBAR_OFF)
        self.track_scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.track_inner = QWidget()
        self.track_list = QVBoxLayout(self.track_inner)
        self.track_list.setContentsMargins(0, 0, 0, 0)
        self.track_list.setSpacing(0)
        self.track_list.addStretch(1)
        self.track_scroll.setWidget(self.track_inner)
        QScroller.grabGesture(self.track_scroll.viewport(), SCROLL_GESTURE)
        tv.addWidget(self.track_scroll, 1)
        self.views.addWidget(track_view)
        self.hide()

    # -- Songliste -------------------------------------------------------------

    def show_grid(self):
        self._switch_view(0)
        self.open_uri = ""

    def _switch_view(self, index):
        """Playlists ↔ Songliste: die Songliste fährt von rechts herein, zurück nach rechts hinaus."""
        views = self.views
        if views.currentIndex() == index:
            return
        if self.view_layer is not None:
            self.view_layer.finish_now()
        if not SMOOTH_UI[0] or not self.isVisible() or views.width() <= 0:
            views.setCurrentIndex(index)
            return
        try:
            old = window_area(views, views.rect())
            views.setCurrentIndex(index)
            page = views.currentWidget()
            page.setGeometry(views.rect())
            if page.layout() is not None:
                page.layout().activate()
            new = window_area(views, views.rect())
        except Exception:  # noqa: BLE001
            log_error("Playlists")
            views.setCurrentIndex(index)
            return
        if self.view_layer is None:
            self.view_layer = SnapshotLayer(views)
        w = views.width()
        back = index == 0

        def draw(p, t):
            if back:
                p.drawPixmap(int(-w * 0.3 * (1 - t)), 0, new)
                p.drawPixmap(int(w * t), 0, old)
            else:
                p.drawPixmap(int(-w * 0.3 * t), 0, old)
                p.drawPixmap(int(w * (1 - t)), 0, new)

        self.view_layer.play(views.rect(), draw, duration=260, curve="OutCubic")

    def _clear_tracks(self):
        for row in self.rows:
            row.hide()
            row.deleteLater()
        self.rows = []
        while self.track_list.count():
            item = self.track_list.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

    def _track_note(self, text):
        self._clear_tracks()
        lbl = plain_label(text, "color: rgba(255,255,255,170); font-size: 15px; padding: 12px;")
        lbl.setWordWrap(True)
        self.track_list.addWidget(lbl)
        self.track_list.addStretch(1)

    def open_playlist(self, uri):
        item = next((it for it in self.items if it["uri"] == uri), {})
        self.open_uri = uri
        self.tv_title.setText(QFontMetrics(self.tv_title.font()).elidedText(item.get("name", "Playlist"), ELIDE_RIGHT, 260))
        self.track_scroll.verticalScrollBar().setValue(0)
        if item.get("liked"):
            self._track_note("Spotify gibt die Lieblingssongs nicht einzeln heraus.\n"
                             "Mit „▶ Alle“ oder „🔀“ spielst du sie ab.")
            self._switch_view(1)
            return
        if self.track_loader is None:
            self.chosen.emit(uri)
            return
        self._track_note("Songs werden geladen …")
        self.track_loader(uri, lambda tracks, u=uri: self._show_tracks(u, tracks))
        self._switch_view(1)          # erst jetzt: Songs aus dem Zwischenspeicher sind schon im Bild

    def _show_tracks(self, uri, tracks):
        if uri != self.open_uri:
            return                        # inzwischen eine andere Playlist geöffnet
        if tracks is None:
            self._track_note("Die Songs dieser Playlist gibt Spotify nicht heraus (z. B. bei fremden oder "
                             "Spotify-eigenen Playlists). Mit „▶ Alle“ oder „🔀“ spielst du sie trotzdem ab.")
            return
        if not tracks:
            self._track_note("Diese Playlist ist leer.")
            return
        self._clear_tracks()
        for i, tr in enumerate(tracks, 1):
            row = TrackRow(i, tr)
            row.set_current(tr["uri"] == self.current_track)
            row.clicked.connect(lambda _=False, t=tr["uri"], u=uri: self.track_chosen.emit(u, t))
            self.track_list.addWidget(row)
            self.rows.append(row)
            if tr.get("image"):
                if tr["image"] in self.pixmaps:
                    row.set_pixmap(self.pixmaps[tr["image"]])
                else:
                    self.images.get(tr["image"], lambda pm, u=tr["image"], r=row: self._row_cover(u, pm, r))
        self.track_list.addStretch(1)

    def _row_cover(self, url, pm, row):
        self.pixmaps[url] = pm
        if alive(row):
            row.set_pixmap(pm)

    def set_current_track(self, uri):
        self.current_track = uri or ""
        for row in self.rows:
            if alive(row):
                row.set_current(row.track.get("uri") == self.current_track)

    def set_tint(self, color):
        dark = QColor(color).darker(330)
        self.setStyleSheet(
            "#plshelf { border-radius: 18px; border: 1px solid rgba(255,255,255,28);"
            f" background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {dark.name()}, stop:1 #070b12); }}")

    def set_items(self, items):
        out = []
        for pl in items or []:
            if not isinstance(pl, dict) or not pl.get("uri"):
                continue
            tracks = pl.get("tracks") if isinstance(pl.get("tracks"), dict) else pl.get("items")
            total = tracks.get("total") if isinstance(tracks, dict) else None
            out.append({"uri": pl["uri"], "name": pl.get("name", ""), "total": total,
                        "image": _best_image(pl.get("images"), 160), "liked": bool(pl.get("liked"))})
        self.items = out
        self.count.setText(f"· {len(out)}" if out else "")
        self._rebuild()
        for it in out:
            if it["image"] and it["image"] not in self.pixmaps:
                self.images.get(it["image"], lambda pm, u=it["image"]: self._loaded(u, pm))

    def _loaded(self, url, pm):
        self.pixmaps[url] = pm
        for card in self.cards.values():
            if card.item.get("image") == url:
                card.set_pixmap(pm)

    def set_current(self, uri):
        self.current = uri or ""
        for key, card in self.cards.items():
            card.set_current(key == self.current)

    def _inner_width(self):
        # Breite des Rasters aus der eigenen Breite (Ränder 12 + 8): die Scrollfläche bekommt ihre neue
        # Breite erst beim nächsten Anordnen – sonst blieben nach dem Aufklappen zu wenige Spalten
        return max(0, self.width() - 20)

    def _cols_for_width(self):
        return max(2, (self._inner_width() + 4) // (self.cell_w + 4))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._cols_for_width() != self._cols:
            self._rebuild()

    def _rebuild(self):
        for card in self.cards.values():
            card.hide()
            card.deleteLater()
        self.cards = {}
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().hide()            # sofort weg (gelöscht wird erst später)
                item.widget().deleteLater()
        cols = self._cols = self._cols_for_width()
        if not self.items:
            lbl = plain_label("Playlists werden geladen …", "color: rgba(255,255,255,150); font-size: 15px;"
                              " padding: 10px;")
            self.grid.addWidget(lbl, 0, 0, 1, cols)
            return
        width = self._inner_width()
        cw = max(80, min(self.cell_w + 30, (width - 4 * (cols - 1)) // cols))
        for i, it in enumerate(self.items):
            card = PlaylistCard(it, cw, cw + 32)
            card.set_pixmap(self.pixmaps.get(it["image"]))
            card.set_current(it["uri"] == self.current)
            card.clicked.connect(lambda _=False, u=it["uri"]: self.open_playlist(u))
            self.grid.addWidget(card, i // cols, i % cols)
            self.cards[it["uri"]] = card

    def name_of(self, uri):
        return next((it["name"] for it in self.items if it["uri"] == uri), "Playlist")

    # -- Ein- und Ausklappen -------------------------------------------------

    def _layer(self):
        parent = self.parentWidget()
        if self.layer is None or self.layer.parentWidget() is not parent:
            self.layer = SnapshotLayer(parent)
        return self.layer

    def finish_anim(self):
        """Laufendes Auf-/Zuklappen sofort zu Ende bringen."""
        self.anim.stop()
        if self.layer is not None:
            self.layer.finish_now()
        if self._closing:
            self.hide()
            self._closing = False

    def slide_open(self, rect):
        if not SMOOTH_UI[0]:
            self._slide_open_plain(rect)
            return
        self.finish_anim()
        if self.isVisible():
            self.setGeometry(rect)
            self.raise_()
            return
        self.show_grid()
        self.setGeometry(rect)
        try:
            bg = window_area(self.parentWidget(), rect)       # was gerade darunter zu sehen ist
            sheet = render_widget(self)
        except Exception:  # noqa: BLE001
            log_error("Playlists")
            self.show()
            self.raise_()
            return
        self.show()                    # liegt schon da, wird aber erst am Ende sichtbar
        self.raise_()
        h = rect.height()

        def draw(p, t):                # die Ablage fährt von unten herein
            p.drawPixmap(0, 0, bg)
            p.drawPixmap(0, int(h * (1 - t)), sheet)

        self._layer().play(rect, draw, duration=300, curve="OutCubic")

    def slide_close(self):
        if not self.isVisible():
            return
        if not SMOOTH_UI[0]:
            self._slide_close_plain()
            return
        self.finish_anim()
        rect = self.geometry()
        try:
            sheet = render_widget(self)
            self.hide()
            bg = window_area(self.parentWidget(), rect)
        except Exception:  # noqa: BLE001
            log_error("Playlists")
            self.hide()
            return
        h = rect.height()

        def draw(p, t):                # nach unten hinaus
            p.drawPixmap(0, 0, bg)
            p.drawPixmap(0, int(h * t), sheet)

        self._layer().play(rect, draw, duration=240, curve="OutCubic")

    def _slide_open_plain(self, rect):
        if not self.isVisible():
            self.show_grid()
        self._closing = False
        self.anim.stop()
        start = QRect(rect.x(), rect.y() + rect.height(), rect.width(), 0) if not self.isVisible() else self.geometry()
        self.setGeometry(start)
        self.show()
        self.raise_()
        self.anim.setStartValue(start)
        self.anim.setEndValue(rect)
        self.anim.start()

    def _slide_close_plain(self):
        self._closing = True
        self.anim.stop()
        g = self.geometry()
        self.anim.setStartValue(g)
        self.anim.setEndValue(QRect(g.x(), g.y() + g.height(), g.width(), 0))
        self.anim.start()

    def _anim_done(self):
        if self._closing:
            self.hide()
            self._closing = False


class MediaCard(QFrame):
    """Große Medien-Karte: Cover, Titel, Fortschritt, Steuerung und Lautstärke."""
    action = pyqtSignal(str)
    volume_set = pyqtSignal(int)
    accent_changed = pyqtSignal(QColor)
    playlists_requested = pyqtSignal()
    playlist_chosen = pyqtSignal(str, str)
    track_chosen = pyqtSignal(str, str)
    shuffle_chosen = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("mediacard")
        self.info = None
        self.cover_key = None
        self.images = ImageLoader(self)
        self.accent = QColor("#14b8a6")
        self._volume_busy = False
        self._apply_bg()

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 10)
        v.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(16)
        self.cover = CoverArt()
        self.cover.setMinimumSize(90, 90)
        top.addWidget(self.cover, 5)
        texts = QVBoxLayout()
        texts.addStretch(1)
        self.kicker = plain_label("MEDIEN", "font-size: 12px; font-weight: 800; letter-spacing: 2px; color: #5eead4;")
        self.title = plain_label("Es läuft nichts", "font-size: 26px; font-weight: 800; color: white;")
        self.sub = plain_label("▶ drücken zum Fortsetzen", "font-size: 16px; color: #e2e8f0;")
        for lbl in (self.title, self.sub):
            lbl.setWordWrap(True)
            lbl.setMinimumWidth(10)
        self._texts = ("Es läuft nichts", "▶ drücken zum Fortsetzen")
        texts.addWidget(self.kicker)
        texts.addWidget(self.title)
        texts.addWidget(self.sub)
        texts.addStretch(1)
        top.addLayout(texts, 6)
        v.addLayout(top, 1)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 1000)
        self.bar.setFixedHeight(4)
        self.bar.setStyleSheet("QProgressBar { background: rgba(255,255,255,40); border: none; border-radius: 2px; }"
                               "QProgressBar::chunk { background: white; border-radius: 2px; }")
        v.addWidget(self.bar)
        times = QHBoxLayout()
        self.pos_lbl = plain_label("0:00", "font-size: 11px; color: #cbd5e1;")
        self.len_lbl = plain_label("0:00", "font-size: 11px; color: #cbd5e1;")
        reserve_width(self.pos_lbl, "00:00")
        reserve_width(self.len_lbl, "00:00")
        self.len_lbl.setAlignment(_enum(Qt, "AlignmentFlag", "AlignRight") | _enum(Qt, "AlignmentFlag", "AlignVCenter"))
        times.addWidget(self.pos_lbl)
        times.addStretch(1)
        times.addWidget(self.len_lbl)
        v.addLayout(times)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)
        flat = "font-size: 20px; padding: 0; background: transparent; color: white;"
        prev_btn = touch_button("⏮", 44, flat)
        self.play_btn = touch_button("▶", 52, "font-size: 22px; padding: 0; background: white; color: #0f172a;"
                                     " border-radius: 26px;")
        next_btn = touch_button("⏭", 44, flat)
        prev_btn.setFixedWidth(44)
        next_btn.setFixedWidth(44)
        self.play_btn.setFixedSize(52, 52)
        prev_btn.clicked.connect(lambda: self.action.emit("previous"))
        self.play_btn.clicked.connect(lambda: self.action.emit("play-pause"))
        next_btn.clicked.connect(lambda: self.action.emit("next"))
        ctrl.addWidget(prev_btn)
        ctrl.addWidget(self.play_btn)
        ctrl.addWidget(next_btn)
        ctrl.addSpacing(10)
        ctrl.addWidget(plain_label("🔈", "font-size: 15px;"))
        self.volume = QSlider(HORIZONTAL)
        self.volume.setRange(0, 100)
        self.volume.setFixedHeight(30)
        self.volume.setStyleSheet(
            "QSlider::groove:horizontal { height: 4px; background: rgba(255,255,255,50); border-radius: 2px; }"
            "QSlider::sub-page:horizontal { background: white; border-radius: 2px; }"
            "QSlider::handle:horizontal { background: white; width: 20px; margin: -8px 0; border-radius: 10px; }"
            "QSlider::sub-page:horizontal:disabled { background: rgba(255,255,255,70); }"
            "QSlider::handle:horizontal:disabled { background: rgba(255,255,255,90); }")
        self.volume.sliderPressed.connect(lambda: setattr(self, "_volume_busy", True))
        self.volume.sliderReleased.connect(self._volume_released)
        self.volume.valueChanged.connect(lambda val: self.vol_lbl.setText(str(val)))
        ctrl.addWidget(self.volume, 1)
        self.vol_lbl = plain_label("–", "font-size: 13px; color: #e2e8f0;")
        self.vol_lbl.setFixedWidth(28)
        ctrl.addWidget(self.vol_lbl)
        v.addLayout(ctrl)

        self._tick = QTimer(self)
        self._tick.timeout.connect(self._update_progress)
        self._tick.start(500)

        # Playlists zum Aufklappen (nur mit verbundenem Spotify)
        self.pl_btn = touch_button("♫ Playlists", 32, "font-size: 13px; font-weight: 700; padding: 0 12px;"
                                   " border-radius: 16px; background: rgba(255,255,255,34); color: white;")
        self.pl_btn.setParent(self)
        self.pl_btn.clicked.connect(self.toggle_shelf)
        self.pl_btn.hide()
        self.shelf = PlaylistShelf(92, self)
        self.shelf.close_requested.connect(self.close_shelf)
        self.shelf.chosen.connect(self._shelf_chosen)
        self.shelf.track_chosen.connect(self._shelf_track)
        self.shelf.shuffle_chosen.connect(self._shelf_shuffle)

    def set_spotify(self, on):
        self.pl_btn.setVisible(bool(on))
        if not on:
            self.close_shelf()
        self._place_pl_btn()

    def _place_pl_btn(self):
        self.pl_btn.adjustSize()
        self.pl_btn.move(self.width() - self.pl_btn.width() - 12, 12)
        self.pl_btn.raise_()

    def toggle_shelf(self):
        if self.shelf.isVisible() and not self.shelf._closing:
            self.close_shelf()
        else:
            self.playlists_requested.emit()
            self.shelf.set_tint(self.accent)
            self.shelf.slide_open(self.rect().adjusted(0, 0, 0, 0))

    def close_shelf(self):
        self.shelf.slide_close()

    def set_playlists(self, items):
        self.shelf.set_items(items)

    def set_context(self, uri):
        self.shelf.set_current(uri)

    def _shelf_chosen(self, uri):
        self.playlist_chosen.emit(uri, self.shelf.name_of(uri))
        self.shelf.set_current(uri)
        QTimer.singleShot(250, self.close_shelf)

    def _shelf_shuffle(self, uri):
        self.shuffle_chosen.emit(uri, self.shelf.name_of(uri))
        self.shelf.set_current(uri)
        QTimer.singleShot(250, self.close_shelf)

    def _shelf_track(self, uri, track_uri):
        self.track_chosen.emit(uri, track_uri)
        self.shelf.set_current(uri)
        self.shelf.set_current_track(track_uri)
        QTimer.singleShot(350, self.close_shelf)

    def _fit_texts(self):
        title, sub = self._texts
        size, text = fit_lines(self.title, title, (26, 22, 19, 17), 2)
        self.title.setStyleSheet(f"font-size: {size}px; font-weight: 800; color: white;")
        self.title.setText(text)
        size, text = fit_lines(self.sub, sub, (16, 14), 2, bold=False)
        self.sub.setStyleSheet(f"font-size: {size}px; color: #e2e8f0;")
        self.sub.setText(text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self._fit_texts)
        self._place_pl_btn()
        if self.shelf.isVisible() and not self.shelf._closing:
            self.shelf.anim.stop()
            self.shelf.setGeometry(self.rect())

    def _apply_bg(self):
        dark = QColor(self.accent).darker(260)
        self.setStyleSheet(
            "#mediacard { border-radius: 20px; border: 1px solid rgba(255,255,255,22);"
            f" background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {dark.name()},"
            " stop:1 rgba(15,23,42,235)); }")

    def _volume_released(self):
        self._volume_busy = False
        self.volume_set.emit(self.volume.value())

    def set_volume(self, percent):
        if percent is not None and not self._volume_busy:
            self.volume.blockSignals(True)
            self.volume.setValue(int(percent))
            self.volume.blockSignals(False)
            self.vol_lbl.setText(str(int(percent)))

    def set_volume_allowed(self, allowed):
        """Aus, wenn sich das Gerät nicht regeln lässt (z. B. Spotify auf dem Handy)."""
        if allowed != self.volume.isEnabled():
            self.volume.setEnabled(allowed)
            if not allowed:
                self.vol_lbl.setText("–")

    def set_media(self, info):
        """info: dict mit title, artist, album, cover, playing, duration, progress, stamp, source."""
        self.info = info
        if not info or not info.get("title"):
            self.kicker.setText("MEDIEN")
            self._texts = ("Es läuft nichts", "▶ drücken zum Fortsetzen")
            self._fit_texts()
            self.play_btn.setText("▶")
            self._set_cover(None)
            self._update_progress()
            return
        source = {"spotify": "SPOTIFY"}.get(info.get("source"), (info.get("player") or "MEDIEN").upper())
        self.kicker.setText(source[:24])
        sub = " · ".join(x for x in (info.get("artist"), info.get("album")) if x)
        self._texts = (info.get("title", ""), sub)
        self._fit_texts()
        self.play_btn.setText("⏸" if info.get("playing") else "▶")
        self._set_cover(info.get("cover") or None)
        self._update_progress()

    def _set_cover(self, url):
        if url == self.cover_key:
            return
        self.cover_key = url
        if not url:
            self.cover.set_pixmap(None, QColor("#14b8a6"))
            self._set_accent(QColor("#14b8a6"))
            return
        if url.startswith("file://"):
            path = QUrl(url).toLocalFile()
            pm = QPixmap(path) if os.path.isfile(path) else None
            self._cover_loaded(url, pm if pm is not None and not pm.isNull() else None)
        else:
            self.images.get(url, lambda pm, u=url: self._cover_loaded(u, pm))

    def _cover_loaded(self, url, pm):
        if url != self.cover_key:
            return
        accent = cover_accent(pm)
        self.cover.set_pixmap(pm, accent)
        self._set_accent(accent)

    def _set_accent(self, color):
        self.accent = color
        self._apply_bg()
        self.kicker.setStyleSheet(f"font-size: 12px; font-weight: 800; letter-spacing: 2px; color: {color.lighter(130).name()};")
        self.accent_changed.emit(color)

    def _update_progress(self):
        info = self.info or {}
        dur = int(info.get("duration") or 0)
        pos = int(info.get("progress") or 0)
        if info.get("playing") and info.get("stamp"):
            pos += int((time.time() - info["stamp"]) * 1000)
        pos = max(0, min(pos, dur)) if dur else 0
        self.pos_lbl.setText(_fmt_ms(pos))
        self.len_lbl.setText(_fmt_ms(dur))
        self.bar.setValue(int(1000 * pos / dur) if dur else 0)


class DashboardPage(QWidget):
    """Startseite wie das PhoneBox-Home: Uhr, Wetter, Medien, Systemwerte."""
    media_action = pyqtSignal(str)
    volume_set = pyqtSignal(int)
    weather_city_requested = pyqtSignal()
    tailscale_requested = pyqtSignal()

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.accent = QColor("#14b8a6")
        self.hist = {"cpu": [], "ram": [], "net": []}
        self.cpu_prev = None
        self.net_prev = None
        self.weather = None

        root = QHBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 26)
        root.setSpacing(14)

        left = QVBoxLayout()
        left.setSpacing(2)
        # Name des Pi – der Punkt zeigt Tailscale (grün = verbunden), antippen öffnet Tailscale
        self.host_btn = QPushButton()
        self.host_btn.setFocusPolicy(NO_FOCUS)
        self.host_btn.setFixedHeight(24)
        self.host_btn.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; }"
                                    "QPushButton:pressed { background: rgba(255,255,255,18); border-radius: 8px; }")
        hl = QHBoxLayout(self.host_btn)
        hl.setContentsMargins(0, 0, 6, 0)
        hl.setSpacing(8)
        self.host_dot = plain_label("●", "font-size: 13px; color: #cbd5e1;")
        self.host = plain_label("", "font-size: 14px; color: #cbd5e1;")
        self.ts_lbl = plain_label("", "font-size: 12px; color: #94a3b8;")
        for wdg in (self.host_dot, self.host, self.ts_lbl):
            wdg.setAttribute(WA_MOUSE_TRANSPARENT, True)
            hl.addWidget(wdg)
        hl.addStretch(1)
        self.host_btn.clicked.connect(self.tailscale_requested.emit)
        left.addStretch(2)
        left.addWidget(self.host_btn)
        clock_row = QHBoxLayout()
        clock_row.setSpacing(4)
        self.clock = plain_label("", "color: white; font-weight: 300;")
        self.secs = plain_label("", "color: white; font-weight: 400;")
        self.secs.setAlignment(_enum(Qt, "AlignmentFlag", "AlignTop"))
        clock_row.addWidget(self.clock)
        clock_row.addWidget(self.secs)
        clock_row.addStretch(1)
        left.addLayout(clock_row)
        self.date = plain_label("", "font-size: 19px; color: #e2e8f0; font-weight: 600;")
        left.addWidget(self.date)

        self.weather_btn = HoldButton()
        wl = QHBoxLayout(self.weather_btn)
        wl.setContentsMargins(0, 4, 4, 4)
        self.w_icon = plain_label("☁️", "font-size: 30px;")
        self.w_temp = plain_label("–", "font-size: 34px; color: white; font-weight: 400;")
        wtexts = QVBoxLayout()
        wtexts.setSpacing(0)
        self.w_line1 = plain_label("Wetter wird geladen …", "font-size: 14px; color: white; font-weight: 600;")
        self.w_line2 = plain_label("", "font-size: 12px; color: #cbd5e1;")
        wtexts.addWidget(self.w_line1)
        wtexts.addWidget(self.w_line2)
        for wdg in (self.w_icon, self.w_temp, self.w_line1, self.w_line2):
            wdg.setAttribute(WA_MOUSE_TRANSPARENT, True)
        wl.addWidget(self.w_icon)
        wl.addWidget(self.w_temp)
        wl.addSpacing(6)
        wl.addLayout(wtexts)
        wl.addStretch(1)
        self.weather_btn.setMinimumHeight(56)
        self.weather_btn.held.connect(self.weather_city_requested.emit)
        self.weather_btn.tapped.connect(self._weather_details)
        left.addWidget(self.weather_btn)
        left.addStretch(3)

        tiles = QGridLayout()
        tiles.setSpacing(10)
        self.t_cpu = StatTile("CPU", "#2dd4bf")
        self.t_gpu = StatTile("GPU", "#a3e635", fixed_max=None)
        self.t_ram = StatTile("RAM", "#c084fc")
        self.t_net = StatTile("NETZWERK", "#fbbf24", fixed_max=None)
        tiles.addWidget(self.t_cpu, 0, 0)
        tiles.addWidget(self.t_gpu, 0, 1)
        tiles.addWidget(self.t_ram, 1, 0)
        tiles.addWidget(self.t_net, 1, 1)
        left.addLayout(tiles, 5)
        # Spalten als feste Behälter: Aufteilung 41 : 59 hängt nicht mehr vom Inhalt ab
        left_box = QWidget()
        left.setContentsMargins(0, 0, 0, 0)
        left_box.setLayout(left)
        ignore_width(left_box)
        root.addWidget(left_box, 412)

        right = QVBoxLayout()
        right.setSpacing(12)
        self.media = MediaCard()
        self.media.action.connect(self.media_action.emit)
        self.media.volume_set.connect(self.volume_set.emit)
        self.media.accent_changed.connect(self._accent)
        right.addWidget(self.media, 62)

        mem = QFrame()
        mem.setObjectName("memcard")
        mem.setStyleSheet("#memcard { background: rgba(30,41,59,150); border: 1px solid rgba(255,255,255,18);"
                          " border-radius: 18px; }")
        ml = QVBoxLayout(mem)
        ml.setContentsMargins(16, 10, 16, 12)
        ml.setSpacing(6)
        mh = QHBoxLayout()
        mh.addWidget(plain_label("ARBEITSSPEICHER", "font-size: 12px; font-weight: 800; letter-spacing: 2px;"
                                 " color: #c4b5fd;"))
        mh.addStretch(1)
        self.uptime = plain_label("", "font-size: 12px; color: #cbd5e1;")
        mh.addWidget(self.uptime)
        ml.addLayout(mh)
        self.r_ram = BarRow("RAM", "qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #a78bfa, stop:1 #e879f9)")
        self.r_swap = BarRow("SWAP", "#94a3b8")
        self.r_disk = BarRow("DISK", "#cbd5e1")
        for row in (self.r_ram, self.r_swap, self.r_disk):
            ml.addWidget(row)
            ml.addStretch(1)
        right.addWidget(mem, 38)
        right_box = QWidget()
        right.setContentsMargins(0, 0, 0, 0)
        right_box.setLayout(right)
        ignore_width(right_box)
        root.addWidget(right_box, 588)
        # Linke Spalte: Breite nur vom Layout. Rechte Spalte behält ihre Breite wie bisher,
        # dort stehen nur die ständig wechselnden Zahlen auf fester Breite (BarRow, MediaCard).
        ignore_width(self.t_cpu, self.t_gpu, self.t_ram, self.t_net,
                     self.weather_btn, self.host_btn, self.date)

        try:
            import socket
            self.host.setText(socket.gethostname())
        except OSError:
            self.host.setText("")
        self.gpu_text = None
        self.tick()

    # -- Aussehen ----------------------------------------------------------

    def _accent(self, color):
        self.accent = color
        self.update()

    def paintEvent(self, event):
        # Der Farbschimmer wird nur neu berechnet, wenn sich Größe oder Farbe ändern –
        # beim Wischen wird dann nur noch ein fertiges Bild kopiert (viel flüssiger).
        center = self.media.geometry().center()
        key = (self.width(), self.height(), QColor(self.accent).rgba(), center.x(), center.y())
        if getattr(self, "_bg_key", None) != key:
            pm = QPixmap(max(1, self.width()), max(1, self.height()))
            pm.fill(QColor("#05080c"))
            bp = QPainter(pm)
            glow = QRadialGradient(center.x(), center.y(), max(self.width(), self.height()) * 0.55)
            c = QColor(self.accent)
            c.setAlpha(70)
            glow.setColorAt(0, c)
            c2 = QColor(self.accent)
            c2.setAlpha(0)
            glow.setColorAt(1, c2)
            bp.fillRect(pm.rect(), QBrush(glow))
            bp.end()
            self._bg, self._bg_key = pm, key
        p = QPainter(self)
        r = event.rect()
        p.drawPixmap(r, self._bg, r)
        p.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        big = max(48, min(int(self.height() * 0.24), int(self.width() * 0.13)))
        self.clock.setStyleSheet(f"color: white; font-weight: 300; font-size: {big}px;")
        self.secs.setStyleSheet(f"color: white; font-weight: 400; font-size: {max(14, big // 4)}px;"
                                f" padding-top: {big // 6}px;")
        reserve_width(self.clock, "00:00")
        reserve_width(self.secs, "00")

    # -- Werte -------------------------------------------------------------

    def tick(self):
        now = datetime.now()
        self.clock.setText(now.strftime("%H:%M"))
        self.secs.setText(now.strftime("%S"))
        self.date.setText(f"{WEEKDAYS[now.weekday()]}, {now.day}. {MONTHS[now.month - 1]}")
        st, self.cpu_prev = read_system_stats(self.cpu_prev)
        cpu, temp = st.get("cpu"), st.get("temp")
        if cpu is not None:
            self.hist["cpu"].append(cpu)
        self.t_cpu.set(f"{cpu:.0f}" if cpu is not None else "–", "%",
                       f"{temp:.0f}°C" if temp is not None else "")
        self.t_cpu.spark.set_values(self.hist["cpu"])
        mem = self._meminfo()
        if mem:
            used = mem["total"] - mem["avail"]
            frac = used / mem["total"]
            self.hist["ram"].append(frac * 100)
            self.t_ram.set(f"{frac * 100:.0f}", "%", f"{used / 1048576:.1f} / {mem['total'] / 1048576:.0f} GB")
            self.t_ram.spark.set_values(self.hist["ram"])
            self.r_ram.set(frac, f"{used / 1048576:.1f} / {mem['total'] / 1048576:.0f} GB")
            if mem.get("swap_total"):
                sw_used = mem["swap_total"] - mem.get("swap_free", 0)
                self.r_swap.set(sw_used / mem["swap_total"],
                                f"{sw_used / 1048576:.0f} / {mem['swap_total'] / 1048576:.0f} GB")
            else:
                self.r_swap.set(0, "–")
        if st.get("disk") is not None:
            self.r_disk.set(st["disk"] / 100, f"{st['disk']:.0f}%")
        if st.get("uptime") is not None:
            self.uptime.setText("Up " + _fmt_duration(st["uptime"]))
        rx, tx = self._net_rates()
        if rx is not None:
            self.hist["net"].append(rx + tx)
            self.t_net.set(self._fmt_rate(rx)[0], self._fmt_rate(rx)[1],
                           f"↑ {' '.join(self._fmt_rate(tx))}" + (f" · {self.ping_ms} ms" if getattr(self, "ping_ms", None) else ""))
            self.t_net.spark.set_values(self.hist["net"])
        if self.gpu_text is None:
            self.t_gpu.set("—", "", "Keine GPU-Daten")
        else:
            self.t_gpu.set(*self.gpu_text)
        for key in self.hist:
            del self.hist[key][:-60]

    @staticmethod
    def _fmt_rate(bps):
        if bps >= 1048576:
            return f"{bps / 1048576:.1f}", "MB/s"
        return f"{bps / 1024:.0f}", "KB/s"

    @staticmethod
    def _meminfo():
        info = {}
        try:
            with open("/proc/meminfo", encoding="ascii") as f:
                for line in f:
                    key, _, rest = line.partition(":")
                    info[key] = int(rest.split()[0])
        except (OSError, ValueError, IndexError):
            return None
        if not info.get("MemTotal"):
            return None
        return {"total": info["MemTotal"], "avail": info.get("MemAvailable", 0),
                "swap_total": info.get("SwapTotal", 0), "swap_free": info.get("SwapFree", 0)}

    def _net_rates(self):
        rx = tx = 0
        try:
            with open("/proc/net/dev", encoding="ascii") as f:
                for line in f.readlines()[2:]:
                    name, _, data = line.partition(":")
                    if name.strip() == "lo":
                        continue
                    parts = data.split()
                    rx += int(parts[0])
                    tx += int(parts[8])
        except (OSError, ValueError, IndexError):
            return None, None
        now = time.time()
        prev, self.net_prev = self.net_prev, (now, rx, tx)
        if not prev or now - prev[0] <= 0:
            return None, None
        dt = now - prev[0]
        return max(0, (rx - prev[1]) / dt), max(0, (tx - prev[2]) / dt)

    def set_gpu(self, mhz):
        self.gpu_text = (f"{mhz:.0f}", "MHz", "Grafiktakt (V3D)") if mhz else None

    def set_tailscale(self, st):
        if not st.get("installed") or not st.get("time"):
            self.host_dot.setStyleSheet("font-size: 13px; color: #cbd5e1;")
            self.ts_lbl.setText("")
            return
        state = st.get("state") if st.get("ok") else ""
        color = TAILSCALE_COLORS.get(state, "#64748b")
        self.host_dot.setStyleSheet(f"font-size: 13px; color: {color};")
        if state == "Running":
            ip = (st.get("self") or {}).get("ip", "")
            self.ts_lbl.setText("Tailscale" + (f" · {ip}" if ip else "")
                                + (f" · über {st['exit_node']}" if st.get("exit_node") else ""))
        else:
            self.ts_lbl.setText("Tailscale · " + TAILSCALE_STATES.get(state, "nicht erreichbar"))

    def set_ping(self, ms):
        self.ping_ms = ms

    def set_weather(self, data):
        self.weather = data
        if not data:
            self.w_icon.setText("🌐")
            self.w_temp.setText("–")
            self.w_line1.setText("Wetter nicht erreichbar")
            self.w_line2.setText("lange drücken = Ort ändern")
            return
        self.w_icon.setText(data["icon"])
        self.w_temp.setText(f"{data['temp']:.0f}°")
        self.w_line1.setText(f"{data['text']} · {data['place']}")
        parts = []
        if data.get("max") is not None:
            parts.append(f"↑{data['max']:.0f}°  ↓{data['min']:.0f}°")
        if data.get("feels") is not None:
            parts.append(f"Gefühlt {data['feels']:.0f}°")
        self.w_line2.setText(" · ".join(parts))

    def _weather_details(self):
        d = self.weather
        if d:
            extra = f" · Wind {d['wind']:.0f} km/h" if d.get("wind") is not None else ""
            self.window().toast(f"{d['icon']} {d['place']}: {d['temp']:.0f}°, {d['text']}{extra}"
                                " – lange drücken, um den Ort zu ändern")


class SwipePager(QWidget):
    """Seiten nebeneinander – mit dem Finger nach links oder rechts wischen (im Kreis).
    Flüssig auch auf dem Pi: Beim Wischen und Umblättern bewegen sich nur Bilder der Seiten,
    erst am Ende steht wieder die echte Seite da (abschaltbar mit "smooth_transitions": false)."""
    index_changed = pyqtSignal(int)
    heading = pyqtSignal(int)      # Umblättern beginnt – Zielseite (z. B. für die Punkte)
    moved = pyqtSignal()           # die echten Seiten haben sich verschoben
    snap_started = pyqtSignal()    # ab jetzt zeigen Bilder die Seiten
    snap_ended = pyqtSignal()

    PRESS = _enum(QEvent, "Type", "MouseButtonPress")
    MOVE = _enum(QEvent, "Type", "MouseMove")
    RELEASE = _enum(QEvent, "Type", "MouseButtonRelease")
    SNAP_AGE_LIVE = 4.0            # Seiten mit Uhr und Live-Werten: Bild nur kurz wiederverwenden
    SNAP_AGE = 20.0

    def __init__(self, parent=None, smooth=True):
        super().__init__(parent)
        self.smooth = bool(smooth)
        self.strip = QWidget(self)
        self.pages = []
        self.index = 0
        self.anim = QPropertyAnimation(self.strip, b"pos", self)       # Weg ohne Bilder
        self.anim.setDuration(260)
        self.anim.setEasingCurve(_enum(QEasingCurve, "Type", "OutCubic"))
        self.anim.finished.connect(self._relayout)
        self.anim.valueChanged.connect(lambda _v: self.moved.emit())
        self.layer = SnapshotLayer(self)
        self.bg = QColor(WINDOW_BG)
        self.decorate = None       # decorate(painter, [(seite, x), …]) – z. B. die Kopfzeile
        self.live_pages = set()
        self._snaps = {}           # id(seite) → (Bild, Zeitpunkt, Größe)
        self._vis = {}             # -1/0/+1 → Seitennummer im Bild
        self._pms = {}
        self._off = 0.0            # Versatz beim Wischen in Pixeln (+ = Inhalt nach rechts)
        self._settle = None        # (von, bis) während der Animation
        self._prewarm = QTimer(self)
        self._prewarm.setSingleShot(True)
        self._prewarm.timeout.connect(self._prewarm_step)
        self._press = None
        self._drag = False
        self._target = None
        self._t0 = 0.0
        QTimer.singleShot(0, lambda: QApplication.instance().installEventFilter(self))   # erst nach dem Aufbau

    def set_pages(self, pages):
        self.layer.finish_now()
        self._snaps = {}
        keep = set(id(p) for p in pages)
        for p in self.pages:
            if id(p) not in keep:
                p.hide()
                if getattr(p, "persistent", False):
                    p.setParent(self)      # z. B. die Startseite: nur ausblenden, nicht löschen
                else:
                    p.setParent(None)
                    p.deleteLater()
        self.pages = list(pages)
        for p in self.pages:
            p.setParent(self.strip)
            p.show()
        self.index = max(0, min(self.index, len(self.pages) - 1))
        self.anim.stop()
        self._relayout()
        self.layer.raise_()
        self.prewarm(900)

    # Seite i liegt im Streifen bei Platz i + 1. Links und rechts ist je ein freier Platz,
    # damit beim Wischen über den Rand (im Kreis) die nächste Seite schon zu sehen ist.

    def _restore_pages(self):
        w, h = self.width(), self.height()
        for i, p in enumerate(self.pages):
            p.setGeometry((i + 1) * w, 0, w, h)

    def _relayout(self):
        w, h = self.width(), self.height()
        self.strip.setGeometry(-(self.index + 1) * w, 0, (len(self.pages) + 2) * w, h)
        self._restore_pages()
        self.moved.emit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.layer.finish_now()
        self.anim.stop()
        self._snaps = {}
        self._relayout()

    def _running(self):
        return self.anim.state() == _enum(QPropertyAnimation, "State", "Running") or self.layer.active()

    def _place_wrap(self, dx):
        """Beim Wischen über den Rand die Seite vom anderen Ende danebenlegen."""
        n, w = len(self.pages), self.width()
        self._restore_pages()
        if n < 2:
            return
        if dx > 0 and self.index == 0:
            self.pages[n - 1].move(0, 0)
        elif dx < 0 and self.index == n - 1:
            self.pages[0].move((n + 1) * w, 0)

    # -- Bilder der Seiten ------------------------------------------------------

    def _snap(self, i, max_age=None):
        page = self.pages[i]
        now = time.monotonic()
        if max_age is None:
            max_age = self.SNAP_AGE_LIVE if page in self.live_pages else self.SNAP_AGE
        hit = self._snaps.get(id(page))
        if hit and now - hit[1] < max_age and hit[2] == self.size():
            return hit[0]
        if page.size() != self.size():
            page.resize(self.size())
        pm = render_widget(page, self.bg)
        self._snaps[id(page)] = (pm, now, QSize(self.size()))
        return pm

    def _begin(self, cur):
        """Ab jetzt zeigen Bilder die Seiten; die echten bleiben stehen, bis alles vorbei ist.
        Die aktuelle Seite wird frisch abgebildet, wenn ihr Bild nicht ganz neu ist."""
        self._prewarm.stop()
        self._vis = {0: cur}
        live = self.pages[cur] in self.live_pages
        self._pms = {0: self._snap(cur, max_age=1.0 if live else 10.0)}
        self._settle = None
        self.snap_started.emit()

    def _ensure_side(self, side):
        if side in self._pms or len(self.pages) < 2:
            return
        idx = (self._vis[0] + side) % len(self.pages)
        self._vis[side] = idx
        self._pms[side] = self._snap(idx)

    def _draw(self, p, t):
        w = self.width()
        if self._settle is None:
            off = self._off
        else:
            off = self._settle[0] + (self._settle[1] - self._settle[0]) * t
        p.fillRect(self.rect(), self.bg)
        placed = []
        for side, idx in sorted(self._vis.items()):
            pm = self._pms.get(side)
            if pm is None or idx >= len(self.pages):
                continue
            x = int(round(off + side * w))
            if x >= w or x + w <= 0:
                continue
            p.drawPixmap(x, 0, pm)
            placed.append((self.pages[idx], x))
        if self.decorate is not None:
            self.decorate(p, placed)

    def _settle_to(self, index, end_off):
        w = max(1, self.width())
        start = self._off
        dist = abs(end_off - start)
        self._settle = (start, float(end_off))
        if index != self.index:
            self.heading.emit(index)
        self.layer.play(self.rect(), self._draw, duration=int(140 + 200 * min(1.0, dist / w)),
                        curve="OutCubic", done=lambda i=index: self._settled(i))

    def _settled(self, index):
        changed = index != self.index
        self.index = index
        self._settle = None
        self._off = 0.0
        self._vis, self._pms = {}, {}
        self._relayout()                 # echte Seiten an den Platz – passiert unter dem letzten Bild
        self.snap_ended.emit()
        if changed:
            self.index_changed.emit(index)
        self._prewarm.start(450)

    def prewarm(self, delay=600):
        """Nachbarseiten bald im Leerlauf abbilden (nach dem Start oder neuen Seiten)."""
        if self.smooth:
            self._prewarm.start(delay)

    def _prewarm_step(self):
        """Im Leerlauf die Nachbarseiten schon einmal abbilden – dann beginnt das Wischen sofort.
        Das erste Abbilden einer Seite ist teuer (Schriften, Bilder, Stile) – danach geht es schnell."""
        if not self.smooth or not UI_READY[0] or len(self.pages) < 2 or not self.isVisible() or self.layer.active():
            return
        if QApplication.mouseButtons() & LEFT_BUTTON:
            self._prewarm.start(600)
            return
        for side in (1, -1):
            idx = (self.index + side) % len(self.pages)
            page = self.pages[idx]
            hit = self._snaps.get(id(page))
            age = self.SNAP_AGE_LIVE if page in self.live_pages else self.SNAP_AGE
            if not hit or time.monotonic() - hit[1] >= age * 0.8 or hit[2] != self.size():
                self._snap(idx)
                self._prewarm.start(80)          # eine Seite pro Schritt – nie lange am Stück
                return

    # -- Umblättern ---------------------------------------------------------------

    def go(self, index, direction=0, animate=True):
        n = len(self.pages)
        if not n:
            return
        wrap = index < 0 or index >= n
        index %= n
        w = self.width()
        self.layer.finish_now()
        if self.anim.state() == _enum(QPropertyAnimation, "State", "Running"):
            self.anim.stop()
            self._relayout()        # vorherige Bewegung sofort zu Ende bringen
        old = self.index
        changed = index != old
        if self.smooth and animate and changed and n > 1 and w > 0 and self.isVisible():
            side = direction or (1 if index > old else -1)
            self._begin(old)
            self._vis[side] = index
            self._pms[side] = self._snap(index)
            self._off = 0.0
            self._settle_to(index, -side * w)
            return
        self._restore_pages()
        self.index = index
        slot = index
        if wrap and changed and direction and n > 1:
            # Kreis: Zielseite direkt neben die aktuelle legen und hinschieben
            slot = old + (1 if direction > 0 else -1)
            self.pages[index].move((slot + 1) * w, 0)
        end = QPoint(-(slot + 1) * w, 0)
        if animate and not self.smooth and self.strip.pos() != end:
            self.anim.setStartValue(self.strip.pos())
            self.anim.setEndValue(end)
            self.anim.start()
        else:
            self._relayout()
        if changed:
            self.index_changed.emit(index)

    def _cancel_press(self):
        target = self._target
        if not alive(target):
            return
        if isinstance(target, QAbstractButton):
            target.setDown(False)
            timer = getattr(target, "_timer", None)
            if isinstance(timer, QTimer):
                timer.stop()

    def eventFilter(self, obj, ev):
        if not isinstance(ev, QMouseEvent):
            return False                    # Zeichnen, Timer usw.: sofort weiter (läuft für jedes Ereignis)
        t = ev.type()
        if t == self.PRESS:
            LAST_INPUT[0] = time.monotonic()
        if t not in (self.PRESS, self.MOVE, self.RELEASE) or len(self.pages) < 2:
            return False
        if not isinstance(obj, QWidget) or not self.isVisible():
            return False
        if not (obj is self or self.isAncestorOf(obj)):
            return False
        pos = _global_pos(ev)
        if t == self.PRESS:
            self._press = None
            if ev.button() != LEFT_BUTTON:
                return False
            if self.layer.active():
                self.layer.finish_now()     # Finger während der Animation: sofort am Ziel
            self._prewarm.stop()
            w = obj
            while w is not None and w is not self:
                if isinstance(w, (QSlider, QLineEdit)):
                    return False           # Schieberegler & Eingaben nicht als Wischen werten
                w = w.parentWidget()
            self._press = pos
            self._drag = False
            self._target = obj
            self._t0 = time.time()
            return False
        if self._press is None:
            return False
        dx, dy = pos.x() - self._press.x(), pos.y() - self._press.y()
        if t == self.MOVE:
            if not (ev.buttons() & LEFT_BUTTON):
                return False
            if not self._drag:
                if abs(dx) > 22 and abs(dx) > 1.4 * abs(dy):
                    self._drag = True
                    self.anim.stop()
                    self._relayout()
                    self._cancel_press()
                    if self.smooth:
                        self._begin(self.index)
                        self._off = float(dx)
                        self._ensure_side(-1 if dx > 0 else 1)
                        self.layer.hold(self.rect(), self._draw)
                else:
                    return False
            if self.smooth:
                w = self.width()
                self._off = float(max(-w, min(w, dx)))
                if self._off:
                    self._ensure_side(-1 if self._off > 0 else 1)
                self.layer.update()
                return True
            self._place_wrap(dx)
            self.strip.move(int(-(self.index + 1) * self.width() + dx), 0)
            self.moved.emit()
            return True
        # Loslassen
        was_drag = self._drag
        self._press = None
        self._drag = False
        if not was_drag:
            return False
        speed = dx / max(0.01, time.time() - self._t0)
        w = self.width()
        n = len(self.pages)
        if dx < -w * 0.18 or speed < -700:
            step = 1
        elif dx > w * 0.18 or speed > 700:
            step = -1
        else:
            step = 0
        if self.smooth and self.layer.active():
            if step:
                self._ensure_side(step)
            self._settle_to((self.index + step) % n, -step * w)
        else:
            self.go(self.index + step, step)
        return False   # der Knopf bekommt das Loslassen, ist aber nicht mehr gedrückt → kein Klick


class SlideStack(QStackedWidget):
    """Seitenwechsel wie bei Handy-Apps: eine neue Seite fährt von rechts herein, zurück zur
    Startseite fährt sie nach rechts hinaus. Bewegt werden nur Bilder der beiden Seiten."""

    def __init__(self, parent=None, smooth=True):
        super().__init__(parent)
        self.smooth = bool(smooth)
        self.home = None
        self.layer = SnapshotLayer(self)
        self._shadow = None
        self._slow = set()             # Seiten, deren Abbild zu lange dauert: ohne Animation
        self._strikes = {}

    def _edge(self):
        if self._shadow is None or self._shadow.height() != self.height():
            self._shadow = _edge_shadow(self.height())
        return self._shadow

    def setCurrentWidget(self, widget):  # noqa: N802 (Qt-Name)
        old = self.currentWidget()
        self.layer.finish_now()
        if (old is widget or widget is None or old is None or not self.smooth or not self.isVisible()
                or self.width() <= 0 or id(old) in self._slow or id(widget) in self._slow):
            super().setCurrentWidget(widget)
            return
        t0 = time.monotonic()
        try:
            old_pm = render_widget(old, WINDOW_BG, live=True)
        except Exception:  # noqa: BLE001
            log_error("Seitenwechsel")
            old_pm = None
        t1 = time.monotonic()
        super().setCurrentWidget(widget)
        if old_pm is None:
            return
        try:
            if widget.size() != self.size():
                widget.setGeometry(self.rect())          # Seite war noch nie zu sehen
            new_pm = render_widget(widget, WINDOW_BG)
        except Exception:  # noqa: BLE001
            log_error("Seitenwechsel")
            return
        slow = [page for page, took in ((old, t1 - t0), (widget, time.monotonic() - t1)) if took > 0.2]
        for page in slow:            # zweimal zu langsam abgebildet: künftig sofort umschalten
            self._strikes[id(page)] = self._strikes.get(id(page), 0) + 1
            if self._strikes[id(page)] >= 2:
                self._slow.add(id(page))
        if slow or not (snapshot_ok(old_pm) and snapshot_ok(new_pm)):
            return
        back = widget is self.home
        w, h = self.width(), self.height()
        shadow = self._edge()

        def draw(p, t):
            if back:     # alte Seite fährt nach rechts hinaus, darunter die Startseite
                under, over = new_pm, old_pm
                x_under, x_over = int(-w * 0.28 * (1 - t)), int(w * t)
                dim = 1 - t
            else:        # neue Seite fährt von rechts herein, die alte weicht etwas nach links
                under, over = old_pm, new_pm
                x_under, x_over = int(-w * 0.28 * t), int(w * (1 - t))
                dim = t
            p.drawPixmap(x_under, 0, under)
            if x_over > 0:
                p.fillRect(QRect(0, 0, x_over, h), QColor(0, 0, 0, int(105 * dim)))
                p.drawPixmap(x_over - shadow.width(), 0, shadow)
            p.drawPixmap(x_over, 0, over)

        self.layer.play(self.rect(), draw, duration=260 if back else 300, curve="OutCubic")


class PageDots(QWidget):
    """Punkte unten wie bei PhoneBox – antippen springt zur Seite."""
    chosen = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.count = 0
        self.current = 0

    def set_state(self, count, current):
        self.count, self.current = count, current
        self.setVisible(count > 1)
        self.update()

    def _geometry(self):
        gap, small, big = 14, 6, 18
        total = (self.count - 1) * gap + big
        x0 = (self.width() - total) / 2
        return x0, gap, small, big

    def paintEvent(self, _event):
        if self.count < 2:
            return
        p = QPainter(self)
        p.setRenderHint(ANTIALIAS)
        p.setPen(_enum(Qt, "PenStyle", "NoPen"))
        x0, gap, small, big = self._geometry()
        y = self.height() / 2
        x = x0
        for i in range(self.count):
            if i == self.current:
                p.setBrush(QColor(255, 255, 255, 230))
                p.drawRoundedRect(int(x), int(y - 3), big, 6, 3, 3)
                x += big + gap - small
            else:
                p.setBrush(QColor(255, 255, 255, 90))
                p.drawEllipse(int(x), int(y - small / 2), small, small)
                x += gap
        p.end()

    def mousePressEvent(self, event):
        if self.count < 2:
            return
        x0, gap, _small, _big = self._geometry()
        px = _local_pos(event).x()
        idx = int(round((px - x0) / gap))
        self.chosen.emit(max(0, min(self.count - 1, idx)))


# ---------------------------------------------------------------------------
# Startseite: Dashboard + Kachel-Seiten zum Wischen
# ---------------------------------------------------------------------------

class TileDragger(QObject):
    """Kacheln im Bearbeiten-Modus verschieben: kurz halten, ziehen, loslassen.
    Am linken/rechten Rand kurz verweilen blättert zur Nachbarseite."""
    PRESS = _enum(QEvent, "Type", "MouseButtonPress")
    MOVE = _enum(QEvent, "Type", "MouseMove")
    RELEASE = _enum(QEvent, "Type", "MouseButtonRelease")
    LIFT_MS = 350
    EDGE = 36

    def __init__(self, home):
        super().__init__(home)
        self.home = home
        self.cand = None          # (Kachel, ID) zwischen Drücken und Anheben
        self.drag = None          # ID der gezogenen Kachel
        self.tile = None
        self.ghost = None
        self.marker = None
        self.target = None        # ("tile", id) | ("add",) | ("end", page) | None
        self.press = None
        self.offset = QPoint()
        self.lift = QTimer(self)
        self.lift.setSingleShot(True)
        self.lift.timeout.connect(self._lift)
        self.edge = QTimer(self)
        self.edge.setSingleShot(True)
        self.edge.timeout.connect(self._edge_flip)
        self.edge_dir = 0
        # nach dem Pager einhängen → läuft vor ihm; erst nach dem Aufbau (spart Tausende Aufrufe beim Start)
        QTimer.singleShot(0, lambda: QApplication.instance().installEventFilter(self))

    def _tile_at(self, obj):
        w = obj
        while w is not None and w is not self.home:
            if isinstance(w, Tile):
                return w
            w = w.parentWidget()
        return None

    def _id_of(self, tile):
        for bid, t in self.home.tiles.items():
            if t is tile:
                return bid
        return None

    def eventFilter(self, obj, ev):
        if self.drag is None and (self.cand is None and not self.home.edit_mode or not isinstance(ev, QMouseEvent)):
            return False                    # schneller Ausstieg: außerhalb des Bearbeitens nichts zu tun
        t = ev.type()
        if t not in (self.PRESS, self.MOVE, self.RELEASE):
            return False
        if self.drag is not None:
            pos = _global_pos(ev)
            if t == self.MOVE:
                self._follow(pos)
                return True
            if t == self.RELEASE:
                QTimer.singleShot(0, self._drop)   # erst das Loslassen zustellen, dann neu aufbauen
                return False
            return True
        if not self.home.edit_mode or not self.home.isVisible() or not isinstance(obj, QWidget):
            return False
        if t == self.PRESS:
            self.cand = None
            if ev.button() != LEFT_BUTTON or not self.home.isAncestorOf(obj):
                return False
            tile = self._tile_at(obj)
            bid = self._id_of(tile) if tile is not None else None
            if bid is None:
                return False
            self.cand = (tile, bid)
            self.press = _global_pos(ev)
            self.lift.start(self.LIFT_MS)
            return False
        if self.cand is None:
            return False
        pos = _global_pos(ev)
        if t == self.MOVE:
            if (pos - self.press).manhattanLength() > 18:
                self.cand = None        # zu früh bewegt → normales Wischen
                self.lift.stop()
            return False
        self.cand = None                # losgelassen vor dem Anheben → normaler Tipp
        self.lift.stop()
        return False

    def _lift(self):
        if self.cand is None or not self.home.edit_mode:
            return
        tile, bid = self.cand
        self.cand = None
        if not alive(tile) or not tile.isVisible() or self.home.tiles.get(bid) is not tile:
            return
        tile.setDown(False)
        tile._timer.stop()
        tile._held = True               # Loslassen öffnet nicht den Editor
        self.drag, self.tile = bid, tile
        src = tile.grab()
        pm = QPixmap(src.size())
        pm.setDevicePixelRatio(src.devicePixelRatio())
        pm.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pm)
        painter.setRenderHint(ANTIALIAS)
        clip = QPainterPath()
        clip.addRoundedRect(1, 1, tile.width() - 2, tile.height() - 2, 16, 16)
        painter.setClipPath(clip)
        painter.drawPixmap(0, 0, src)
        painter.end()
        self.ghost = QLabel(self.home)
        self.ghost.setStyleSheet("background: transparent;")
        self.ghost.setPixmap(pm)
        self.ghost.setAttribute(WA_MOUSE_TRANSPARENT, True)
        self.ghost.resize(pm.size())
        eff = QGraphicsOpacityEffect(self.ghost)
        eff.setOpacity(0.88)
        self.ghost.setGraphicsEffect(eff)
        dim = QGraphicsOpacityEffect(tile)
        dim.setOpacity(0.25)
        tile.setGraphicsEffect(dim)
        self.offset = tile.mapToGlobal(QPoint(0, 0)) - self.press
        self.marker = QFrame(self.home)
        self.marker.setAttribute(WA_MOUSE_TRANSPARENT, True)
        self.marker.setStyleSheet("background: rgba(56,189,248,0.18); border: 3px solid #38bdf8;"
                                  " border-radius: 16px;")
        self.marker.hide()
        self.ghost.show()
        self.ghost.raise_()
        self._follow(self.press)

    def _page(self):
        pages = self.home.pager.pages
        i = self.home.pager.index
        return pages[i] if 0 <= i < len(pages) else None

    def _follow(self, pos):
        if self.ghost is None:
            return
        self.ghost.move(self.home.mapFromGlobal(pos + self.offset))
        self.ghost.raise_()
        page = self._page()
        self.target = None
        rect = None
        if page is not None and page is self.home.extra_page:
            self.target = ("newpage",)
            if alive(self.home.extra_hint):
                hint = self.home.extra_hint
                rect = QRect(hint.mapToGlobal(QPoint(0, 0)), hint.size())
        elif page is not None and page in self.home.app_pages:
            for bid, tile in self.home.tiles.items():
                if bid == self.drag or not alive(tile) or not page.isAncestorOf(tile):
                    continue
                g = QRect(tile.mapToGlobal(QPoint(0, 0)), tile.size())
                if g.contains(pos):
                    self.target, rect = ("tile", bid), g
                    break
            add = getattr(self.home, "add_tile", None)
            if self.target is None and alive(add) and page.isAncestorOf(add):
                g = QRect(add.mapToGlobal(QPoint(0, 0)), add.size())
                if g.contains(pos):
                    self.target, rect = ("add",), g
            if self.target is None:
                self.target = ("end", page)
        if rect is not None:
            self.marker.setGeometry(QRect(self.home.mapFromGlobal(rect.topLeft()), rect.size()))
            self.marker.show()
            self.marker.raise_()
            self.ghost.raise_()
        else:
            self.marker.hide()
        # am Rand verweilen = umblättern
        x = self.home.mapFromGlobal(pos).x()
        d = -1 if x < self.EDGE else (1 if x > self.home.width() - self.EDGE else 0)
        if d != self.edge_dir:
            self.edge_dir = d
            self.edge.stop()
            if d:
                self.edge.start(600)

    def _edge_flip(self):
        if self.drag is None or not self.edge_dir:
            return
        pages = self.home.pager.pages
        nxt = self.home.pager.index + self.edge_dir
        if 0 <= nxt < len(pages) and pages[nxt] in self.home.app_pages:
            self.home.pager.go(nxt, self.edge_dir)
        self.edge.start(900)       # weiter blättern, solange der Finger am Rand bleibt

    def _drop(self):
        bid, target = self.drag, self.target
        self.cancel()
        if bid is None or target is None:
            return
        buttons = self.home.cfg.get("buttons", [])
        ids = [b.get("id") for b in buttons]
        btns = {b.get("id"): b for b in buttons}
        if bid not in ids:
            return
        flags = {i: bool(btns[i].get("newpage")) for i in ids}   # True = Kachel beginnt eine Seite
        before = [(i, flags[i]) for i in ids]
        old = ids.index(bid)
        rest = [i for i in ids if i != bid]
        if target[0] == "tile":
            if target[1] not in rest:
                return
            t_old = ids.index(target[1])
            pos = rest.index(target[1]) + (1 if old < t_old else 0)
        elif target[0] in ("add", "newpage"):
            pos = len(rest)
        else:
            on_page = [b for b, t in self.home.tiles.items()
                       if b != bid and alive(t) and target[1].isAncestorOf(t)]
            if not on_page:
                return
            pos = max(rest.index(b) for b in on_page if b in rest) + 1
        # Beginnt die gezogene Kachel eine Seite, übernimmt die nächste diese Rolle
        if flags[bid]:
            flags[bid] = False
            if old + 1 < len(ids):
                flags[ids[old + 1]] = True
        if target[0] == "tile" and old > ids.index(target[1]) and flags[target[1]]:
            flags[target[1]] = False                     # sie nimmt den Platz am Seitenanfang ein
            flags[bid] = True
        if target[0] == "newpage":
            flags[bid] = True
        new = rest[:pos] + [bid] + rest[pos:]
        if [(i, flags[i]) for i in new] == before:
            return
        for i, on in flags.items():
            if on:
                btns[i]["newpage"] = True
            else:
                btns[i].pop("newpage", None)
        self.home.reorder_requested.emit(new)

    def cancel(self):
        self.lift.stop()
        self.edge.stop()
        self.edge_dir = 0
        self.cand = None
        if alive(self.tile):
            self.tile.setGraphicsEffect(None)
        for w in (self.ghost, self.marker):
            if alive(w):
                w.hide()
                w.deleteLater()
        self.ghost = self.marker = self.tile = None
        self.drag = None
        self.target = None


class HomePage(QWidget):
    tile_tapped = pyqtSignal(dict)
    tile_held = pyqtSignal(dict)
    add_requested = pyqtSignal()
    exit_requested = pyqtSignal()
    fullscreen_requested = pyqtSignal()
    edit_requested = pyqtSignal()
    pin_requested = pyqtSignal()
    wipe_requested = pyqtSignal()
    rebuilt = pyqtSignal()
    page_changed = pyqtSignal(int)
    reorder_requested = pyqtSignal(list)
    sleep_requested = pyqtSignal()

    HEADER_H = 50
    DOTS_H = 22
    MEDIA_H = 46

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.edit_mode = False
        self.tiles = {}
        self.app_pages = []
        self.setObjectName("homepage")
        self.setAttribute(WA_STYLED_BG, True)
        self.setStyleSheet("#homepage { background: #05080c; }")

        self.pager = SwipePager(self, smooth=cfg.get("smooth_transitions", True))
        self.pager.bg = QColor("#05080c")
        self.pager.index_changed.connect(self._index_changed)
        self.pager.moved.connect(self._place_overlays)
        self.pager.heading.connect(lambda i: self.dots.set_state(len(self.pager.pages), i))
        self.pager.snap_started.connect(self._snap_started)
        self.pager.snap_ended.connect(self._place_overlays)
        self.pager.decorate = self._decorate
        self._deco = None
        self.dashboard = DashboardPage(cfg)
        self.dashboard.persistent = True
        self.pager.live_pages = {self.dashboard}

        # Kopfzeile (nur auf den App-Seiten)
        self.header = QWidget(self)
        top = QHBoxLayout(self.header)
        top.setContentsMargins(10, 6, 10, 0)
        top.addWidget(plain_label("TouchDeck", "font-size: 20px; font-weight: 700;"))
        top.addStretch(1)
        self.clock = plain_label("", "font-size: 20px; color: #94a3b8;")
        top.addWidget(self.clock)
        top.addSpacing(10)
        self.wipe_btn = touch_button("🧹 Daten", 38)
        self.wipe_btn.clicked.connect(self.wipe_requested.emit)
        self.pin_btn = touch_button("🔒 PIN", 38)
        self.pin_btn.clicked.connect(self.pin_requested.emit)
        self.exit_btn = touch_button("✕ Beenden", 38, "background: #7f1d1d;")
        self.exit_btn.clicked.connect(self.exit_requested.emit)
        for btn in (self.wipe_btn, self.pin_btn, self.exit_btn):
            btn.hide()
            top.addWidget(btn)
        self.edit_btn = touch_button("✎ Bearbeiten", 38)
        self.edit_btn.setCheckable(True)
        # Ob der Bearbeiten-Modus aufgeht, entscheidet das Hauptfenster (evtl. mit PIN)
        self.edit_btn.clicked.connect(
            lambda: (self.edit_btn.setChecked(self.edit_mode), self.edit_requested.emit()))
        top.addWidget(self.edit_btn)
        self.sleep_btn = touch_button("🌙", 38, "font-size: 20px; padding: 0 10px;")
        self.sleep_btn.clicked.connect(self.sleep_requested.emit)
        top.addWidget(self.sleep_btn)
        self.full_btn = touch_button("⛶", 38, "font-size: 22px; padding: 0 10px;")
        self.full_btn.clicked.connect(self.fullscreen_requested.emit)
        top.addWidget(self.full_btn)

        self.media = MediaBar(self)
        self.media.media_changed.connect(lambda _on: (self._place_overlays(), self.schedule_rebuild()))
        self.dots = PageDots(self)
        self.dots.chosen.connect(self._dot_chosen)

        self._rebuild_timer = QTimer(self)
        self._rebuild_timer.setSingleShot(True)
        self._rebuild_timer.setInterval(60)
        self._rebuild_timer.timeout.connect(self.rebuild)

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._tick)
        self._clock_timer.start(1000)
        self._tick()
        self.add_tile = None
        self.extra_page = self.extra_hint = None
        self.dragger = TileDragger(self)

    # -- Allgemein -----------------------------------------------------------

    @property
    def has_dashboard(self):
        return bool((self.cfg.get("dashboard") or {}).get("enabled", True))

    def on_dashboard(self):
        return self.has_dashboard and self.pager.index == 0

    def _tick(self):
        self.clock.setText(datetime.now().strftime("%H:%M"))
        if self.isVisible() and self.on_dashboard():
            self.dashboard.tick()

    def schedule_rebuild(self):
        self._rebuild_timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.pager.setGeometry(self.rect())
        self._place_overlays()
        self._rebuild_timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        self._rebuild_timer.start()

    def _apps_offset(self):
        """Wo die App-Seiten gerade stehen: 0 = ganz zu sehen, None = gar nicht (Startseite).
        Beim Wischen fahren Kopfzeile und Musik-Leiste mit den App-Seiten mit."""
        if not self.has_dashboard or self.dashboard.parent() is not self.pager.strip:
            return 0
        w = self.width()
        x = self.dashboard.mapTo(self, QPoint(0, 0)).x()
        if x >= w or x <= -w:
            return 0
        if x == 0:
            return None
        return x - w if x > 0 else x + w

    def _place_overlays(self):
        w, h = self.width(), self.height()
        off = self._apps_offset()
        x = off or 0
        self.header.setGeometry(x, 0, w, self.HEADER_H)
        self.dots.setGeometry(0, h - self.DOTS_H, w, self.DOTS_H)
        self.media.setGeometry(10 + x, h - self.DOTS_H - self.MEDIA_H - 2, w - 20, self.MEDIA_H)
        if self.pager.layer.active():
            self.header.hide()              # während des Übergangs zeichnet der Übergang sie mit
            self.media.hide()
        else:
            self.header.setVisible(off is not None)
            self.media.setVisible(off is not None and self.media.has_media)
        for wdg in (self.header, self.media, self.dots):
            wdg.raise_()

    def _snap_started(self):
        """Kopfzeile und Musik-Leiste fahren beim Wischen mit den App-Seiten mit – als Bild."""
        self.header.setGeometry(0, 0, self.width(), self.HEADER_H)
        self.media.setGeometry(10, self.height() - self.DOTS_H - self.MEDIA_H - 2, self.width() - 20, self.MEDIA_H)
        self._deco = (render_widget(self.header),
                      render_widget(self.media) if self.media.has_media else None)
        self.header.hide()
        self.media.hide()

    def _decorate(self, p, placed):
        if not self._deco:
            return
        dash = self.dashboard if self.has_dashboard else None
        apps = [x for page, x in placed if page is not dash]
        if not apps:
            return                          # nur die Startseite zu sehen: keine Kopfzeile
        x = apps[0] if any(page is dash for page, _x in placed) else 0
        hdr, med = self._deco
        p.drawPixmap(x, 0, hdr)
        if med is not None:
            p.drawPixmap(x + 10, self.height() - self.DOTS_H - self.MEDIA_H - 2, med)

    def _index_changed(self, index):
        self.dots.set_state(len(self.pager.pages), index)
        self._place_overlays()
        if self.on_dashboard():
            self.dashboard.tick()
        self.page_changed.emit(index)

    def _dot_chosen(self, index):
        self.pager.go(index, 0)

    def go_dashboard(self):
        if self.has_dashboard:
            self.pager.go(0, 0, animate=False)

    def set_edit_mode(self, on):
        self.dragger.cancel()
        self.edit_mode = on
        self.edit_btn.setChecked(on)
        self.edit_btn.setText("✓ Fertig" if on else "✎ Bearbeiten")
        for btn in (self.wipe_btn, self.pin_btn, self.exit_btn):
            btn.setVisible(on)
        self.rebuild()

    # -- Kachel-Seiten -------------------------------------------------------

    def rebuild(self):
        bottom = self.DOTS_H + 6 + (self.MEDIA_H + 6 if self.media.has_media else 0)
        w = max(self.width() - 16, 200)
        h = max(self.height() - self.HEADER_H - bottom - 8, 150)
        cols = int(self.cfg.get("columns") or 0) or max(3, min(6, w // 165))
        rows = int(self.cfg.get("rows") or 0) or max(2, min(5, h // 120))

        buttons = list(self.cfg.get("buttons", []))
        items = buttons + (["ADD"] if self.edit_mode or not buttons else [])

        # Kacheln mit Größe (1x1, 2x1, 1x2, 2x2) der Reihe nach ins Raster packen
        pages = []
        grid_used = None

        def new_page():
            nonlocal grid_used
            pages.append([])
            grid_used = [[False] * cols for _ in range(rows)]

        def fits(r, c, w, h):
            if r + h > rows or c + w > cols:
                return False
            return all(not grid_used[r + dr][c + dc] for dr in range(h) for dc in range(w))

        def place(item, w, h):
            for r in range(rows):
                for c in range(cols):
                    if fits(r, c, w, h):
                        for dr in range(h):
                            for dc in range(w):
                                grid_used[r + dr][c + dc] = True
                        pages[-1].append((item, r, c, w, h))
                        return True
            return False

        new_page()
        for item in items:
            if item != "ADD" and item.get("newpage") and pages[-1]:
                new_page()                 # diese Kachel beginnt eine eigene Seite
            size = "1x1" if item == "ADD" else str(item.get("size") or "1x1")
            try:
                iw, ih = (int(x) for x in size.lower().split("x"))
            except ValueError:
                iw, ih = 1, 1
            iw, ih = max(1, min(iw, cols)), max(1, min(ih, rows))
            if not place(item, iw, ih):
                new_page()
                place(item, iw, ih)

        if self.edit_mode and buttons:
            pages.append([])               # leere Seite zum Hinziehen
        self.dragger.cancel()
        self.tiles = {}
        self.add_tile = None
        self.extra_page = self.extra_hint = None
        widgets = []
        for placed in pages:
            page = QWidget()
            grid = QGridLayout(page)
            grid.setContentsMargins(8, self.HEADER_H + 4, 8, bottom)
            grid.setSpacing(10)
            used = [[False] * cols for _ in range(rows)]
            for item, r, c, iw, ih in placed:
                for dr in range(ih):
                    for dc in range(iw):
                        used[r + dr][c + dc] = True
                if item == "ADD":
                    tile = Tile("＋", "Neu", "#334155", edit_mode=True)
                    tile.tapped.connect(self.add_requested.emit)
                    self.add_tile = tile
                else:
                    cls = {"earnwatch": EarnTile, "printer": PrinterTile, "claude": ClaudeTile}.get(item.get("type"), Tile)
                    tile = cls(item.get("icon"), item.get("name", ""), item.get("color"),
                               image=item.get("image", ""), edit_mode=self.edit_mode)
                    tile.tapped.connect(lambda b=item: self.tile_tapped.emit(b))
                    tile.held.connect(lambda b=item: self.tile_held.emit(b))
                    self.tiles[item.get("id")] = tile
                grid.addWidget(tile, r, c, ih, iw)
            if not placed:
                hint = plain_label("＋  Neue Seite\nKachel hierher ziehen",
                                   "font-size: 20px; font-weight: 600; color: rgba(255,255,255,140);"
                                   " border: 3px dashed rgba(255,255,255,70); border-radius: 18px;")
                hint.setAlignment(ALIGN_CENTER)
                grid.addWidget(hint, 0, 0, rows, cols)
                used = [[True] * cols for _ in range(rows)]
                self.extra_page, self.extra_hint = page, hint
            for r in range(rows):
                for c in range(cols):
                    if not used[r][c]:
                        grid.addWidget(QWidget(), r, c)
            for r in range(rows):
                grid.setRowStretch(r, 1)
            for c in range(cols):
                grid.setColumnStretch(c, 1)
            widgets.append(page)

        self.app_pages = widgets
        self.pager.set_pages(([self.dashboard] if self.has_dashboard else []) + widgets)
        self.dots.set_state(len(self.pager.pages), self.pager.index)
        self._place_overlays()
        self.rebuilt.emit()


# ---------------------------------------------------------------------------
# Webseiten innerhalb der App
# ---------------------------------------------------------------------------

_LocalPage = None


def local_page_class():
    """Webseite, die selbstsignierte Zertifikate nur im Heimnetz akzeptiert."""
    global _LocalPage
    if _LocalPage is not None:
        return _LocalPage
    _view, base_page, _profile, _settings = webengine()

    class LocalPage(base_page):
        def __init__(self, profile, parent=None):
            super().__init__(profile, parent)
            if QT6:
                self.certificateError.connect(self._cert_error_qt6)
            # Kamera, Mikrofon, Standort, Bildschirm, Benachrichtigungen: immer ablehnen
            if hasattr(self, "permissionRequested"):
                self.permissionRequested.connect(lambda perm: perm.deny())
            elif hasattr(self, "featurePermissionRequested"):
                denied = _enum(base_page, "PermissionPolicy", "PermissionDeniedByUser")
                self.featurePermissionRequested.connect(
                    lambda url, feature: self.setFeaturePermission(url, feature, denied))

        def acceptNavigationRequest(self, url, _type, is_main_frame):  # noqa: N802 (Qt-Name)
            # Nur normale Webseiten – keine lokalen Dateien (file://) oder Skript-Links
            scheme = url.scheme().lower()
            allowed = ("http", "https", "about") if is_main_frame else \
                ("http", "https", "about", "data", "blob")
            return scheme in allowed

        if not QT6:
            def certificateError(self, error):  # noqa: N802 (Qt-Name)
                return is_local_host(error.url().host())

        def _cert_error_qt6(self, error):
            if is_local_host(error.url().host()):
                error.acceptCertificate()
            else:
                error.rejectCertificate()

        def createWindow(self, _type):  # noqa: N802 (Qt-Name)
            # Links, die ein neues Fenster öffnen wollen, im selben Fenster laden
            return self

    _LocalPage = LocalPage
    return LocalPage


class WebKeyTarget:
    """Schickt die Tasten der Bildschirmtastatur an die gerade offene Webseite."""

    def __init__(self, area):
        self.area = area

    def key(self, key, text=""):
        view = self.area._cur()
        if view is None:
            return
        target = view.focusProxy() or view
        for typ in (EV_KEY_PRESS, EV_KEY_RELEASE):
            QCoreApplication.sendEvent(target, QKeyEvent(typ, key, NO_MODIFIER, text))

    def insert(self, text):
        for ch in text:
            self.key(0, ch)

    def backspace(self):
        self.key(KEY_BACKSPACE)


class WebArea(QWidget):
    home_requested = pyqtSignal()

    def __init__(self, zoom, parent=None):
        super().__init__(parent)
        self.zoom = float(zoom or 1.0)
        self.profile = None
        self._warm = None
        self.views = {}
        self.order = []
        self.current = None
        self.names = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        bar = QWidget()
        bar.setObjectName("webbar")
        bar.setAttribute(WA_STYLED_BG, True)
        bar.setStyleSheet("#webbar { background: #111827; }")
        top = QHBoxLayout(bar)
        top.setContentsMargins(6, 4, 6, 4)
        top.setSpacing(6)
        home = touch_button("⌂ Start", 40, "font-weight: 600; background: #2563eb;")
        back = touch_button("←", 40)
        fwd = touch_button("→", 40)
        reload_ = touch_button("↻", 40)
        for b in (back, fwd, reload_):
            b.setFixedWidth(52)
        self.title = plain_label("", "font-size: 17px; font-weight: 600;")
        close = touch_button("✕", 40)
        close.setFixedWidth(52)
        home.clicked.connect(self.home_requested.emit)
        back.clicked.connect(lambda: self._cur() and self._cur().back())
        fwd.clicked.connect(lambda: self._cur() and self._cur().forward())
        reload_.clicked.connect(lambda: self._cur() and self._cur().reload())
        close.clicked.connect(self.close_current)
        kb_btn = touch_button("⌨", 40)
        kb_btn.setFixedWidth(52)
        kb_btn.clicked.connect(self.toggle_keyboard)
        for wdg in (home, back, fwd, reload_):
            top.addWidget(wdg)
        top.addWidget(self.title, 1)
        top.addWidget(kb_btn)
        top.addWidget(close)
        self.bar = bar
        root.addWidget(bar)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        # Bildschirmtastatur für Webseiten (z. B. Kopplungscode, Anmeldung)
        self.kb = Keyboard()
        self.kb.setFixedHeight(200)
        self.kb.target = WebKeyTarget(self)
        self.kb.enter.connect(lambda: self.kb.target.key(KEY_RETURN, "\r"))
        self.kb.hide()
        root.addWidget(self.kb)

        # Vollbild-Seiten (z. B. PhoneBox): kleine schwebende Knöpfe statt Leiste
        self.float_home = touch_button("⌂", 44, "font-size: 22px; padding: 0;"
                                       " background: rgba(15,23,42,215); border: 2px solid rgba(255,255,255,90); border-radius: 22px;", )
        self.float_home.setParent(self)
        self.float_home.setFixedSize(44, 44)
        self.float_home.clicked.connect(self.home_requested.emit)
        self.float_kb = touch_button("⌨", 44, "font-size: 18px; padding: 0;"
                                     " background: rgba(15,23,42,215); border: 2px solid rgba(255,255,255,90); border-radius: 22px;")
        self.float_kb.setParent(self)
        self.float_kb.setFixedSize(44, 44)
        self.float_kb.clicked.connect(self.toggle_keyboard)
        for floating in (self.float_home, self.float_kb):
            floating.setProperty("td_float", True)      # in Übergangsbildern über dem Browser zeichnen
        self.float_home.hide()
        self.float_kb.hide()
        self.kiosk = False

    def toggle_keyboard(self):
        view = self._cur()
        self.kb.setVisible(not self.kb.isVisible())
        if view is not None:
            view.setFocus()
        self._place_floats()

    def _set_kiosk(self, on):
        self.kiosk = on
        self.bar.setVisible(not on)
        self.float_home.setVisible(on)
        self.float_kb.setVisible(on)
        self._place_floats()

    def _place_floats(self):
        self.float_home.move(6, self.height() - 50 - (self.kb.height() if self.kb.isVisible() else 0))
        self.float_kb.move(56, self.float_home.y())
        self.float_home.raise_()
        self.float_kb.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_floats()

    def _cur(self):
        return self.views.get(self.current)

    def _ensure_profile(self):
        if self.profile is None:
            _view, _page, profile_cls, settings_cls = webengine()
            # Eigenes Profil, damit Logins/Cookies erhalten bleiben
            self.profile = profile_cls("touchdeck", self.window())
            self.profile.setPersistentCookiesPolicy(
                _enum(profile_cls, "PersistentCookiesPolicy", "ForcePersistentCookies"))
            for path in (self.profile.persistentStoragePath(), self.profile.cachePath()):
                if path:
                    private_dir(path)
            settings = self.profile.settings()
            attr = lambda n: _enum(settings_cls, "WebAttribute", n)  # noqa: E731
            safe = {
                "LocalContentCanAccessFileUrls": False,   # Webseiten dürfen keine Dateien lesen
                "LocalContentCanAccessRemoteUrls": False,
                "PluginsEnabled": False,
                "AllowRunningInsecureContent": False,
                "AllowGeolocationOnInsecureOrigins": False,
                "JavascriptCanAccessClipboard": False,    # Zwischenablage bleibt privat
                "ScreenCaptureEnabled": False,
            }
            for name, value in safe.items():
                try:
                    settings.setAttribute(attr(name), value)
                except AttributeError:
                    pass
            # Keine Downloads aus Webseiten heraus
            self.profile.downloadRequested.connect(self._block_download)
        return self.profile

    def _block_download(self, item):
        item.cancel()
        self.window().toast("Downloads sind in TouchDeck aus Sicherheitsgründen gesperrt")

    def clear_data(self):
        """Cookies, Logins und Zwischenspeicher der Webseiten löschen."""
        self.drop_all()
        if self.profile is not None:
            self.profile.clearHttpCache()
            self.profile.cookieStore().deleteAllCookies()
            if hasattr(self.profile, "clearAllVisitedLinks"):
                self.profile.clearAllVisitedLinks()
        # Gespeicherte Seitendaten werden beim nächsten Start ganz entfernt
        try:
            private_dir(CACHE_DIR)
            open(os.path.join(CACHE_DIR, "wipe-web-data"), "w").close()
        except OSError:
            pass

    def warmup(self):
        """Startet den Browser-Teil im Hintergrund, damit die erste Seite schnell aufgeht."""
        if self._warm is not None:
            return
        try:
            page = local_page_class()(self._ensure_profile(), self)
            page.setUrl(QUrl("about:blank"))
            self._warm = page
        except Exception:  # noqa: BLE001 – Vorladen ist nur ein Bonus
            pass

    def open(self, btn):
        bid = btn["id"]
        url = normalize_url(btn.get("target", ""))
        self.names[bid] = btn.get("name", "")
        view = self.views.get(bid)
        if view is not None and view.property("td_url") != url:
            self.drop(bid)
            view = None
        if view is None:
            try:
                view_cls = webengine()[0]
            except ImportError:
                self.window().toast("Browser-Teil fehlt: sudo apt install python3-pyqt6.qtwebengine")
                self.home_requested.emit()
                return
            view = view_cls()
            view.setPage(local_page_class()(self._ensure_profile(), view))
            try:
                zoom = float(btn.get("zoom") or self.zoom)
            except (TypeError, ValueError):
                zoom = self.zoom
            view.setZoomFactor(max(0.3, min(3.0, zoom)))
            view.setProperty("td_url", url)
            view.loadProgress.connect(lambda p, b=bid: self._progress(b, p))
            view.loadFinished.connect(lambda ok, b=bid: self._finished(b, ok))
            view.urlChanged.connect(lambda _u, b=bid: self._progress(b, 100))
            view.load(QUrl(url))
            self.stack.addWidget(view)
            self.views[bid] = view
        self.current = bid
        if bid in self.order:
            self.order.remove(bid)
        self.order.append(bid)
        self.stack.setCurrentWidget(view)
        self.title.setText(self._label(bid))
        self._set_kiosk(bool(btn.get("kiosk")))
        self.kb.hide()
        while len(self.order) > MAX_CACHED_PAGES:
            self.drop(self.order[0])

    def _label(self, bid):
        """Name der Seite, mit Schloss und Adresse, wenn man woanders gelandet ist."""
        name = self.names.get(bid, "")
        view = self.views.get(bid)
        if view is None:
            return name
        url = view.url()
        lock = "🔒" if url.scheme() == "https" else "🔓"
        start_host = QUrl(view.property("td_url")).host()
        host = url.host()
        if host and host != start_host:
            return f"{lock} {name} · {host}"
        return f"{lock} {name}"

    def _progress(self, bid, p):
        if bid == self.current:
            label = self._label(bid)
            self.title.setText(label if p >= 100 else f"{label}  ·  {p} %")

    def _finished(self, bid, ok):
        if bid == self.current:
            self.title.setText(self._label(bid))
            if not ok:
                self.window().toast("Seite nicht erreichbar – Adresse prüfen")

    def drop(self, bid):
        view = self.views.pop(bid, None)
        if bid in self.order:
            self.order.remove(bid)
        if view is not None:
            self.stack.removeWidget(view)
            view.deleteLater()
        if self.current == bid:
            self.current = None

    def drop_all(self):
        for bid in list(self.views):
            self.drop(bid)
        if self._warm is not None:
            self._warm.deleteLater()
            self._warm = None

    def close_current(self):
        if self.current:
            self.drop(self.current)
        self.home_requested.emit()


# ---------------------------------------------------------------------------
# Rückfrage-Fenster und Hinweise
# ---------------------------------------------------------------------------

class Overlay(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("overlay")
        self.setAttribute(WA_STYLED_BG, True)
        self.setStyleSheet(
            "#overlay { background: rgba(0, 0, 0, 170); }"
            "#box { background: #1e293b; border-radius: 18px; }"
        )
        self._callback = None

        self.box = QFrame()
        self.box.setObjectName("box")
        self.box.setMinimumWidth(300)
        self.box.setMaximumWidth(520)
        bl = QVBoxLayout(self.box)
        bl.setContentsMargins(22, 20, 22, 20)
        bl.setSpacing(18)
        self.msg = plain_label("", "font-size: 19px;")
        self.msg.setWordWrap(True)
        self.msg.setAlignment(ALIGN_CENTER)
        row = QHBoxLayout()
        self.no_btn = touch_button("Abbrechen", 52, "background: #334155;")
        self.yes_btn = touch_button("OK", 52)
        self.no_btn.clicked.connect(self.hide)
        self.yes_btn.clicked.connect(self._yes)
        row.addWidget(self.no_btn, 1)
        row.addWidget(self.yes_btn, 1)
        bl.addWidget(self.msg)
        bl.addLayout(row)

        outer = QVBoxLayout(self)
        outer.addStretch(1)
        mid = QHBoxLayout()
        mid.addStretch(1)
        mid.addWidget(self.box, 3)
        mid.addStretch(1)
        outer.addLayout(mid)
        outer.addStretch(1)
        self.hide()

    def ask(self, text, yes_text, callback, danger=False):
        self._callback = callback
        self.msg.setText(text)
        self.yes_btn.setText(yes_text)
        color = "#dc2626" if danger else "#2563eb"
        self.yes_btn.setStyleSheet(f"background: {color}; font-weight: 600;")
        self.sync()
        self.show()
        self.raise_()

    def sync(self):
        if self.parentWidget():
            self.setGeometry(self.parentWidget().rect())

    def _yes(self):
        self.hide()
        cb, self._callback = self._callback, None
        if cb:
            cb()


class Toast(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setTextFormat(PLAIN_TEXT)
        self.setWordWrap(True)
        self.setAlignment(ALIGN_CENTER)
        self.setStyleSheet(
            "#toast { background: #334155; color: white; border-radius: 14px;"
            " padding: 10px 18px; font-size: 17px; }"
        )
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_text(self, text, ms=3500):
        parent = self.parentWidget()
        self.setText(text)
        self.setMaximumWidth(max(200, parent.width() - 40))
        self.adjustSize()
        self.move((parent.width() - self.width()) // 2, 10)  # oben, damit die Tastatur frei bleibt
        self.show()
        self.raise_()
        self._timer.start(ms)


# ---------------------------------------------------------------------------
# Spotify (offizielle Web-API, Anmeldung per PKCE – kein Passwort in TouchDeck)
# ---------------------------------------------------------------------------

def _b64url(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


class SpotifyClient(QObject):
    playing_changed = pyqtSignal(bool)
    state_changed = pyqtSignal(object)    # Wiedergabe-Zustand (dict) oder None
    devices_changed = pyqtSignal(list)
    playlists_changed = pyqtSignal(list)
    login_changed = pyqtSignal(bool)
    message = pyqtSignal(str)
    api_status = pyqtSignal(str)   # "" = alles gut, sonst Fehlerbeschreibung zum Anzeigen

    def __init__(self, parent=None):
        super().__init__(parent)
        self.nam = QNetworkAccessManager(self)
        if hasattr(self.nam, "setRedirectPolicy"):
            self.nam.setRedirectPolicy(REDIRECT_POLICY)
        self.client_id = ""
        self.refresh_token = ""
        self.access_token = ""
        self.expires_at = 0.0
        self._verifier = None
        self._oauth_state = None
        self._refreshing = False
        self._waiting = []
        self.last_state = None
        self._errors = {}
        self.blocked_until = 0.0       # Spotify hat „zu viele Anfragen“ gemeldet – bis dahin Ruhe
        self._pl_cache = (0.0, None)   # (Zeit, Liste) der Playlists
        self._pl_waiting = []
        self._items_cache = {}         # Playlist → (Zeit, Songs)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.refresh_state)
        self._load()

    # -- Anmeldung -------------------------------------------------------------

    @property
    def logged_in(self):
        return bool(self.client_id and self.refresh_token)

    def _load(self):
        try:
            with open(SPOTIFY_TOKEN_FILE, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return
        self.client_id = str(data.get("client_id", ""))
        self.refresh_token = str(data.get("refresh_token", ""))

    def _save(self):
        # Nur für den eigenen Benutzer lesbar – der Schlüssel erlaubt Zugriff aufs Konto
        private_dir(CONFIG_DIR)
        tmp = SPOTIFY_TOKEN_FILE + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"client_id": self.client_id, "refresh_token": self.refresh_token}, f)
        os.replace(tmp, SPOTIFY_TOKEN_FILE)

    def logout(self):
        self.refresh_token = ""
        self.access_token = ""
        self.last_state = None
        try:
            self._save()
        except OSError:
            pass
        self.poll.stop()
        self.login_changed.emit(False)
        self.state_changed.emit(None)

    def auth_url(self, client_id):
        self.client_id = client_id
        self._verifier = _b64url(os.urandom(64))
        challenge = _b64url(hashlib.sha256(self._verifier.encode()).digest())
        self._oauth_state = _b64url(os.urandom(16))
        return SPOTIFY_ACCOUNTS + "/authorize?" + urlencode({
            "response_type": "code",
            "client_id": client_id,
            "scope": SPOTIFY_SCOPES,
            "redirect_uri": SPOTIFY_REDIRECT,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
            "state": self._oauth_state,
        })

    def finish_login(self, url_text):
        params = parse_qs(urlparse(url_text).query)
        if not self._oauth_state or params.get("state", [""])[0] != self._oauth_state:
            self.message.emit("Spotify-Anmeldung abgebrochen (ungültige Antwort)")
            return
        if "error" in params:
            self.message.emit("Spotify-Anmeldung abgelehnt")
            return
        code = params.get("code", [""])[0]
        self._oauth_state = None
        self._token_request({"grant_type": "authorization_code", "code": code,
                             "redirect_uri": SPOTIFY_REDIRECT, "client_id": self.client_id,
                             "code_verifier": self._verifier}, first=True)

    def _token_request(self, form, first=False):
        req = QNetworkRequest(QUrl(SPOTIFY_ACCOUNTS + "/api/token"))
        req.setHeader(CONTENT_TYPE_HEADER, "application/x-www-form-urlencoded")
        reply = self.nam.post(req, urlencode(form).encode())
        reply.finished.connect(lambda r=reply: self._token_done(r, first))

    def _token_done(self, reply, first):
        data = bytes(reply.readAll())
        reply.deleteLater()
        self._refreshing = False
        try:
            js = json.loads(data.decode("utf-8") or "{}")
        except ValueError:
            js = {}
        if not isinstance(js, dict) or "access_token" not in js:
            self._waiting = []
            err = js.get("error", "") if isinstance(js, dict) else ""
            if first:
                self.message.emit("Spotify-Anmeldung fehlgeschlagen – Client ID und Redirect-URI prüfen")
            elif err == "invalid_grant":
                self.message.emit("Spotify-Anmeldung abgelaufen – bitte neu verbinden")
                self.logout()
            else:
                self.message.emit("Spotify ist gerade nicht erreichbar")
            return
        self.access_token = js["access_token"]
        self.expires_at = time.time() + int(js.get("expires_in", 3600)) - 60
        if js.get("refresh_token"):
            self.refresh_token = js["refresh_token"]
        try:
            self._save()
        except OSError:
            pass
        if first:
            self.login_changed.emit(True)
        waiting, self._waiting = self._waiting, []
        for fn in waiting:
            fn()

    def _with_token(self, fn):
        if not self.logged_in:
            return
        if self.access_token and time.time() < self.expires_at:
            fn()
            return
        self._waiting.append(fn)
        if not self._refreshing:
            self._refreshing = True
            self._token_request({"grant_type": "refresh_token", "refresh_token": self.refresh_token,
                                 "client_id": self.client_id})

    # -- Anfragen ----------------------------------------------------------------

    def blocked_for(self):
        return max(0, int(self.blocked_until - time.time() + 0.99))

    def api(self, method, path, params=None, body=None, callback=None, retry=True):
        wait = self.blocked_for()
        if wait:
            # Während Spotify bremst, nichts schicken – sonst verlängert sich die Sperre
            if method != "GET":
                self.message.emit(f"Spotify bremst gerade – in {wait} s geht es wieder")
            elif callback:
                callback(None)
            return

        def go():
            url = SPOTIFY_API + path + ("?" + urlencode(params) if params else "")
            req = QNetworkRequest(QUrl(url))
            req.setRawHeader(b"Authorization", f"Bearer {self.access_token}".encode())
            data = b""
            if body is not None or method in ("PUT", "POST"):
                req.setHeader(CONTENT_TYPE_HEADER, "application/json")
                data = json.dumps(body).encode() if body is not None else b""
            if method == "GET":
                reply = self.nam.get(req)
            else:
                reply = self.nam.sendCustomRequest(req, method.encode(), data)
            reply.finished.connect(
                lambda r=reply: self._api_done(r, method, path, params, body, callback, retry))
        self._with_token(go)

    def _api_done(self, reply, method, path, params, body, callback, retry):
        status = reply.attribute(HTTP_STATUS_ATTR)
        status = int(status) if status is not None else 0
        if status == 429:
            try:
                after = int(bytes(reply.rawHeader(b"Retry-After")).decode() or "0")
            except ValueError:
                after = 0
            self.blocked_until = max(self.blocked_until, time.time() + min(3600, max(10, after)))
            QTimer.singleShot(int((self.blocked_until - time.time()) * 1000) + 500, self._unblocked)
        data = bytes(reply.readAll())
        reply.deleteLater()
        if status == 401 and retry:
            self.access_token = ""
            self.api(method, path, params, body, callback, retry=False)
            return
        js = None
        if data:
            try:
                js = json.loads(data.decode("utf-8"))
            except ValueError:
                js = None
        if status == 0 or status >= 400:
            detail = ""
            if isinstance(js, dict) and isinstance(js.get("error"), dict):
                detail = str(js["error"].get("message", ""))
            if method == "GET":
                if status == 0:
                    text = "Spotify ist nicht erreichbar – Internetverbindung prüfen"
                elif status == 403:
                    text = ("Spotify verweigert den Zugriff (403)" + (f": {detail}" if detail else "")
                            + " – ist dein Konto in der Spotify-App unter „User Management“"
                            " eingetragen und hast du Premium?")
                elif status == 429:
                    text = f"Spotify bremst gerade (zu viele Anfragen) – wieder in {self.blocked_for()} s"
                else:
                    text = f"Spotify-Fehler {status}" + (f": {detail}" if detail else "")
                self._errors[path] = text
                self.api_status.emit(" · ".join(dict.fromkeys(self._errors.values())))
            if method != "GET":
                detail = ""
                if isinstance(js, dict) and isinstance(js.get("error"), dict):
                    detail = str(js["error"].get("message", ""))
                reason = js["error"].get("reason", "") if isinstance(js, dict) and isinstance(js.get("error"), dict) else ""
                if reason == "VOLUME_CONTROL_DISALLOW":
                    self.message.emit("Spotify erlaubt bei diesem Gerät (z. B. Handy) keine Lautstärke von außen")
                elif status == 404:
                    self.message.emit("Kein aktives Spotify-Gerät – auf der Spotify-Seite ein Gerät wählen")
                elif status == 429:
                    self.message.emit(f"Spotify bremst gerade – in {self.blocked_for()} s geht es wieder")
                elif status == 0:
                    self.message.emit("Spotify ist gerade nicht erreichbar")
                else:
                    self.message.emit(f"Spotify-Fehler {status}" + (f": {detail}" if detail else ""))
            elif callback:
                callback(None)
            return
        if method == "GET" and path in self._errors:
            del self._errors[path]
            self.api_status.emit(" · ".join(dict.fromkeys(self._errors.values())))
        if callback:
            callback(js)

    # -- Wiedergabe --------------------------------------------------------------

    def _unblocked(self):
        if self.blocked_for():
            return
        self._errors = {k: v for k, v in self._errors.items() if "bremst" not in v}
        self.api_status.emit(" · ".join(dict.fromkeys(self._errors.values())))
        self.refresh_state()

    def refresh_state(self):
        if self.blocked_for():
            return
        self.api("GET", "/me/player", {"additional_types": "track,episode"}, callback=self._state_done)

    def _state_done(self, js):
        if js is None and self.blocked_for():
            return                          # gebremst: alten Stand behalten
        self.last_state = js if isinstance(js, dict) else None
        self.state_changed.emit(self.last_state)
        self.playing_changed.emit(bool((self.last_state or {}).get("is_playing")))

    def _soon(self, _js=None):
        QTimer.singleShot(350, self.refresh_state)

    def play_pause(self):
        st = self.last_state or {}
        if st.get("is_playing"):
            self.api("PUT", "/me/player/pause", callback=self._soon)
        else:
            self.api("PUT", "/me/player/play", callback=self._soon)

    def next(self):
        self.api("POST", "/me/player/next", callback=self._soon)

    def previous(self):
        self.api("POST", "/me/player/previous", callback=self._soon)

    def set_volume(self, percent):
        self.api("PUT", "/me/player/volume", {"volume_percent": int(percent)}, callback=self._soon)

    def set_shuffle(self, on):
        self.api("PUT", "/me/player/shuffle", {"state": "true" if on else "false"}, callback=self._soon)

    def set_repeat(self, mode):
        self.api("PUT", "/me/player/repeat", {"state": mode}, callback=self._soon)

    def seek(self, ms):
        self.api("PUT", "/me/player/seek", {"position_ms": int(ms)}, callback=self._soon)

    def load_devices(self):
        self.api("GET", "/me/player/devices",
                 callback=lambda js: self.devices_changed.emit((js or {}).get("devices", [])))

    def transfer(self, device_id):
        self.api("PUT", "/me/player", body={"device_ids": [device_id], "play": True}, callback=self._soon)

    def load_playlists(self, force=False):
        """Lieblingssongs + alle eigenen und gefolgten Playlists (seitenweise, höchstens 200).
        Hält das Ergebnis 10 Minuten, damit Aufklappen keine neuen Anfragen kostet."""
        stamp, cached = self._pl_cache
        if cached is not None and not force and time.time() - stamp < 600:
            self.playlists_changed.emit(cached)
            return
        if self._pl_waiting:
            return                          # läuft schon
        self._pl_waiting.append(True)
        collected = []

        def emit():
            items = list(collected)
            uid = getattr(self, "user_id", "")
            if uid:
                # „Lieblingssongs“ sind bei Spotify keine Playlist, lassen sich aber so abspielen
                items.insert(0, {"uri": f"spotify:user:{uid}:collection", "name": "Lieblingssongs",
                                 "liked": True, "images": []})
            self._pl_waiting.clear()
            if collected:
                self._pl_cache = (time.time(), items)
            elif self._pl_cache[1] is not None:
                items = self._pl_cache[1]   # Fehler/gebremst: alte Liste zeigen
            self.playlists_changed.emit(items)

        def got(js):
            js = js if isinstance(js, dict) else {}
            collected.extend(p for p in (js.get("items") or []) if isinstance(p, dict))
            nxt = str(js.get("next") or "")
            if nxt.startswith(SPOTIFY_API + "/") and len(collected) < 200:
                self.api("GET", nxt[len(SPOTIFY_API):], None, callback=got)
            else:
                emit()

        def start(_js=None):
            if isinstance(_js, dict) and _js.get("id"):
                self.user_id = str(_js["id"])
            self.api("GET", "/me/playlists", {"limit": 50}, callback=got)

        if getattr(self, "user_id", ""):
            start()
        else:
            self.api("GET", "/me", None, callback=start)

    def play_context(self, uri, track_uri=None):
        body = {"context_uri": uri}
        if track_uri:
            body["offset"] = {"uri": track_uri}      # genau bei diesem Song beginnen
        self.api("PUT", "/me/player/play", None, body=body, callback=self._soon)

    def shuffle_context(self, uri):
        self.api("PUT", "/me/player/shuffle", {"state": "true"}, callback=lambda _js: self.play_context(uri))

    def load_playlist_items(self, uri, callback):
        """Songs einer Playlist (höchstens 500). callback(Liste) oder callback(None) bei Fehler."""
        pid = str(uri).rsplit(":", 1)[-1]
        if not re.fullmatch(r"[A-Za-z0-9]{10,40}", pid):
            callback(None)
            return
        stamp, cached = self._items_cache.get(uri, (0, None))
        if cached is not None and time.time() - stamp < 300:
            callback(cached)
            return
        out = []
        user_cb = callback

        def callback(result):
            if result:
                self._items_cache[uri] = (time.time(), result)
            user_cb(result)

        def got(js):
            if not isinstance(js, dict):
                callback(out if out else None)
                return
            for entry in js.get("items") or []:
                if not isinstance(entry, dict):
                    continue
                tr = entry.get("item") or entry.get("track")     # seit 2026 „item“, vorher „track“
                if not isinstance(tr, dict) or not tr.get("uri") or tr.get("is_local"):
                    continue
                album = tr.get("album") or {}
                out.append({"uri": tr["uri"], "name": tr.get("name", ""),
                            "artist": ", ".join(a.get("name", "") for a in tr.get("artists") or [] if isinstance(a, dict)),
                            "duration": int(tr.get("duration_ms") or 0),
                            "image": _best_image(album.get("images") or tr.get("images"), 64)})
            nxt = str(js.get("next") or "")
            if nxt.startswith(SPOTIFY_API + "/") and len(out) < 500:
                self.api("GET", nxt[len(SPOTIFY_API):], None, callback=got)
            else:
                callback(out)

        self.api("GET", f"/playlists/{pid}/items", {"limit": 100}, callback=got)


class ImageLoader(QObject):
    """Lädt Cover-Bilder aus dem Netz und merkt sie sich."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.nam = QNetworkAccessManager(self)
        self.cache = {}
        self.pending = {}

    def get(self, url, callback):
        if not url or not (url.startswith("https://") or url.startswith("http://127.0.0.1:")):
            callback(None)  # nur verschlüsselte Bildadressen
            return
        if url in self.cache:
            callback(self.cache[url])
            return
        if url in self.pending:
            self.pending[url].append(callback)
            return
        self.pending[url] = [callback]
        reply = self.nam.get(QNetworkRequest(QUrl(url)))
        reply.finished.connect(lambda r=reply, u=url: self._done(r, u))

    def _done(self, reply, url):
        data = bytes(reply.readAll())
        ok = reply.error() == NET_NO_ERROR and len(data) <= MAX_LOGO_BYTES
        reply.deleteLater()
        pm = QPixmap()
        if not ok or not pm.loadFromData(data):
            pm = None
        if pm is not None:
            if len(self.cache) > 80:
                self.cache.clear()
            self.cache[url] = pm
        for cb in self.pending.pop(url, []):
            try:
                cb(pm)
            except RuntimeError:
                pass


def _best_image(images, size=300):
    """Aus Spotifys Bilderliste eines passender Größe nehmen."""
    images = [i for i in (images or []) if isinstance(i, dict) and i.get("url")]
    if not images:
        return ""
    images.sort(key=lambda i: abs((i.get("width") or size) - size))
    return images[0]["url"]


def _fmt_ms(ms):
    s = max(0, int(ms or 0) // 1000)
    return f"{s // 60}:{s % 60:02d}"


_SpotifyLoginPage = None


def spotify_login_page_class():
    """Anmeldeseite, die den Rücksprung zu 127.0.0.1 abfängt (kein Server nötig)."""
    global _SpotifyLoginPage
    if _SpotifyLoginPage is None:
        base = local_page_class()

        class SpotifyLoginPage(base):
            redirected = pyqtSignal(str)

            def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802
                text = url.toString()
                if text.startswith(SPOTIFY_REDIRECT):
                    self.redirected.emit(text)
                    return False
                return super().acceptNavigationRequest(url, nav_type, is_main_frame)

        _SpotifyLoginPage = SpotifyLoginPage
    return _SpotifyLoginPage


class SpotifyPage(QWidget):
    home_requested = pyqtSignal()

    def __init__(self, client, web_area, parent=None):
        super().__init__(parent)
        self.client = client
        self.web_area = web_area
        self.images = ImageLoader(self)
        self.login_view = None
        self.cover_url = ""
        self.cover_pm = None
        self.progress_ms = 0
        self.duration_ms = 0
        self.playing = False
        self.state_time = time.time()
        self.repeat_mode = "off"
        self._volume_busy = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.stack = QStackedWidget()
        root.addWidget(self.stack)
        self._build_setup()
        self._build_login()
        self._build_player()

        self.client.state_changed.connect(self.show_state)
        self.client.devices_changed.connect(self._show_devices)
        self.client.playlists_changed.connect(self._show_playlists)
        self.client.login_changed.connect(self._login_changed)
        self.client.api_status.connect(self._api_status)

        self._tick = QTimer(self)
        self._tick.timeout.connect(self._advance)
        self._tick.start(500)

    # -- Einrichtung -----------------------------------------------------------

    def _bar(self, title, back_text="⌂ Start"):
        bar = QWidget()
        bar.setObjectName("spbar")
        bar.setAttribute(WA_STYLED_BG, True)
        bar.setStyleSheet("#spbar { background: #111827; }")
        h = QHBoxLayout(bar)
        h.setContentsMargins(6, 4, 6, 4)
        h.setSpacing(6)
        back = touch_button(back_text, 40, "font-weight: 600; background: #2563eb;")
        h.addWidget(back)
        lbl = plain_label(title, "font-size: 17px; font-weight: 600;")
        h.addWidget(lbl, 1)
        return bar, h, back, lbl

    def _build_setup(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        bar, _h, back, _lbl = self._bar("🎵 Spotify verbinden")
        back.clicked.connect(self.home_requested.emit)
        v.addWidget(bar)
        info = plain_label(
            "Einmalig einrichten (braucht Spotify Premium):\n"
            "1. Am PC developer.spotify.com/dashboard öffnen, mit deinem Spotify-Konto anmelden, "
            "„Create app“ wählen.\n"
            f"2. Name „TouchDeck“, Redirect URI genau so eintragen: {SPOTIFY_REDIRECT}\n"
            "    Bei den APIs „Web API“ ankreuzen und speichern.\n"
            "3. Die „Client ID“ der App unten eintragen und „Verbinden“ tippen.",
            "font-size: 14px; color: #cbd5e1; padding: 4px 10px;")
        info.setWordWrap(True)
        v.addWidget(info)
        row = QHBoxLayout()
        row.setContentsMargins(8, 0, 8, 0)
        self.client_edit = QLineEdit()
        self.client_edit.setPlaceholderText("Client ID (32 Zeichen)")
        self.client_edit.setFixedHeight(40)
        self.client_edit.setText(self.client.client_id)
        connect = touch_button("Verbinden", 40, "background: #1db954; color: black; font-weight: 700;")
        connect.clicked.connect(self._start_login)
        row.addWidget(self.client_edit, 1)
        row.addWidget(connect)
        v.addLayout(row)
        self.kb = Keyboard()
        self.kb.target = self.client_edit
        self.kb.enter.connect(self._start_login)
        kb_wrap = QWidget()
        kl = QVBoxLayout(kb_wrap)
        kl.setContentsMargins(8, 0, 8, 4)
        kl.addWidget(self.kb)
        v.addWidget(kb_wrap, 1)
        self.setup_page = page
        self.stack.addWidget(page)

    def _build_login(self):
        page = QWidget()
        self.login_layout = QVBoxLayout(page)
        self.login_layout.setContentsMargins(0, 0, 0, 0)
        self.login_layout.setSpacing(0)
        bar, _h, back, _lbl = self._bar("Bei Spotify anmelden (am besten mit E-Mail und Passwort)",
                                        "✕ Abbrechen")
        back.clicked.connect(self._cancel_login)
        self.login_layout.addWidget(bar)
        self.login_page = page
        self.stack.addWidget(page)

    def _start_login(self):
        cid = self.client_edit.text().strip().lower()
        if not CLIENT_ID_RE.match(cid):
            self.window().toast("Die Client ID hat 32 Zeichen (0–9, a–f) – bitte prüfen")
            return
        try:
            view_cls = webengine()[0]
        except ImportError:
            self.window().toast("Browser-Teil fehlt: sudo apt install python3-pyqt6.qtwebengine")
            return
        self._drop_login_view()
        view = view_cls()
        page = spotify_login_page_class()(self.web_area._ensure_profile(), view)
        page.redirected.connect(self._redirected)
        view.setPage(page)
        view.setZoomFactor(self.web_area.zoom)
        view.load(QUrl(self.client.auth_url(cid)))
        self.login_layout.addWidget(view, 1)
        self.login_view = view
        self.stack.setCurrentWidget(self.login_page)

    def _redirected(self, url_text):
        self.client.finish_login(url_text)
        QTimer.singleShot(0, self._drop_login_view)
        self.stack.setCurrentWidget(self.player_page)
        self.window().toast("Spotify wird verbunden …")

    def _cancel_login(self):
        self._drop_login_view()
        self.stack.setCurrentWidget(self.setup_page)

    def _drop_login_view(self):
        if self.login_view is not None:
            self.login_layout.removeWidget(self.login_view)
            self.login_view.deleteLater()
            self.login_view = None

    def _login_changed(self, ok):
        if ok:
            self.window().toast("Spotify ist verbunden 🎉")
            self.open()
        else:
            self.stack.setCurrentWidget(self.setup_page)

    # -- Player ------------------------------------------------------------------

    def _build_player(self):
        page = QWidget()
        page.setObjectName("spplayer")
        page.setAttribute(WA_STYLED_BG, True)
        self.player_page = page
        self.accent = QColor("#1db954")
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        bar, h, back, self.top_title = self._bar("🎵 Spotify")
        bar.setStyleSheet("#spbar { background: transparent; }")
        back.clicked.connect(self.home_requested.emit)
        pill = ("font-size: 15px; padding: 0 14px; border-radius: 20px; background: rgba(255,255,255,26);"
                " color: white;")
        self.device_btn = touch_button("🔈 Gerät", 40, pill)
        self.device_btn.clicked.connect(self._open_devices)
        logout = touch_button("⏏", 40, pill)
        logout.setFixedWidth(48)
        logout.clicked.connect(self._ask_logout)
        h.addWidget(self.device_btn)
        h.addWidget(logout)
        v.addWidget(bar)

        body = QHBoxLayout()
        body.setContentsMargins(16, 2, 16, 0)
        body.setSpacing(20)
        self.cover = CoverArt()
        body.addWidget(self.cover)

        info = QVBoxLayout()
        info.setSpacing(4)
        self.kicker = plain_label("SPIELT GERADE", "font-size: 12px; font-weight: 800; letter-spacing: 2px;"
                                  " color: #1db954;")
        self.title_lbl = plain_label("Gerade läuft nichts", "font-size: 24px; font-weight: 800; color: white;")
        self.title_lbl.setWordWrap(True)
        self.artist_lbl = plain_label("Wähle unten eine Playlist oder oben ein Gerät",
                                      "font-size: 16px; color: rgba(255,255,255,210);")
        self.artist_lbl.setWordWrap(True)
        self.album_lbl = plain_label("", "font-size: 14px; color: rgba(255,255,255,140);")
        self.error_lbl = plain_label("", "font-size: 14px; color: #fbbf24;")
        self.error_lbl.setWordWrap(True)
        self.error_lbl.hide()
        self.here_btn = touch_button("▶ Auf diesem Pi abspielen", 42,
                                     "background: #1db954; color: black; font-weight: 700; border-radius: 21px;")
        self.here_btn.clicked.connect(self._play_here)
        self.here_btn.hide()
        info.addStretch(1)
        info.addWidget(self.kicker)
        info.addWidget(self.title_lbl)
        info.addWidget(self.artist_lbl)
        info.addWidget(self.album_lbl)
        info.addWidget(self.error_lbl)
        info.addWidget(self.here_btn)
        info.addSpacing(6)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(5)
        self.bar.setRange(0, 1000)
        self.bar.setStyleSheet(
            "QProgressBar { background: rgba(255,255,255,45); border: none; border-radius: 2px; }"
            "QProgressBar::chunk { background: white; border-radius: 2px; }")
        info.addWidget(self.bar)
        times = QHBoxLayout()
        self.pos_lbl = plain_label("0:00", "font-size: 12px; color: rgba(255,255,255,170);")
        self.len_lbl = plain_label("0:00", "font-size: 12px; color: rgba(255,255,255,170);")
        times.addWidget(self.pos_lbl)
        times.addStretch(1)
        times.addWidget(self.len_lbl)
        info.addLayout(times)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(6)
        toggle = ("QPushButton { font-size: 20px; padding: 0; background: transparent; color: rgba(255,255,255,150);"
                  " border-radius: 22px; }"
                  " QPushButton:checked { color: #1db954; background: rgba(29,185,84,40); }")
        flat = "font-size: 26px; padding: 0; background: transparent; color: white; border-radius: 26px;"
        self.shuffle_btn = touch_button("🔀", 44, toggle)
        self.shuffle_btn.setCheckable(True)
        self.shuffle_btn.setFixedWidth(48)
        self.shuffle_btn.clicked.connect(lambda on: self.client.set_shuffle(on))
        prev_btn = touch_button("⏮", 52, flat)
        self.play_btn = touch_button("▶", 64, "font-size: 28px; padding: 0; background: white; color: black;"
                                     " border-radius: 32px;")
        next_btn = touch_button("⏭", 52, flat)
        prev_btn.setFixedWidth(56)
        next_btn.setFixedWidth(56)
        self.play_btn.setFixedSize(64, 64)
        prev_btn.clicked.connect(self.client.previous)
        self.play_btn.clicked.connect(self.client.play_pause)
        next_btn.clicked.connect(self.client.next)
        self.repeat_btn = touch_button("🔁", 44, toggle)
        self.repeat_btn.setCheckable(True)
        self.repeat_btn.setFixedWidth(48)
        self.repeat_btn.clicked.connect(self._cycle_repeat)
        ctrl.addStretch(1)
        for b in (self.shuffle_btn, prev_btn, self.play_btn, next_btn, self.repeat_btn):
            ctrl.addWidget(b)
        ctrl.addStretch(1)
        info.addLayout(ctrl)

        vol = QHBoxLayout()
        vol.addWidget(plain_label("🔈", "font-size: 16px;"))
        self.volume = QSlider(HORIZONTAL)
        self.volume.setRange(0, 100)
        self.volume.setFixedHeight(30)
        self.volume.setStyleSheet(
            "QSlider::groove:horizontal { height: 5px; background: rgba(255,255,255,50); border-radius: 2px; }"
            "QSlider::sub-page:horizontal { background: white; border-radius: 2px; }"
            "QSlider::handle:horizontal { background: white; width: 20px; margin: -8px 0; border-radius: 10px; }"
            "QSlider::sub-page:horizontal:disabled { background: rgba(255,255,255,70); }"
            "QSlider::handle:horizontal:disabled { background: rgba(255,255,255,90); }")
        self.volume.sliderPressed.connect(lambda: setattr(self, "_volume_busy", True))
        self.volume.sliderReleased.connect(self._volume_released)
        vol.addWidget(self.volume, 1)
        vol.addWidget(plain_label("🔊", "font-size: 16px;"))
        info.addLayout(vol)
        info.addStretch(1)
        body.addLayout(info, 1)
        v.addLayout(body, 1)

        # Leiste unten: Playlists aufklappen
        self.pl_handle = touch_button("▴   Meine Playlists", 44,
                                      "font-size: 16px; font-weight: 700; color: white; border-radius: 16px;"
                                      " background: rgba(255,255,255,22); border: 1px solid rgba(255,255,255,30);")
        self.pl_handle.clicked.connect(self._toggle_shelf)
        hw = QHBoxLayout()
        hw.setContentsMargins(12, 2, 12, 8)
        hw.addWidget(self.pl_handle)
        v.addLayout(hw)
        self.shelf = PlaylistShelf(116, page)
        self.shelf.track_loader = self.client.load_playlist_items
        self.shelf.chosen.connect(self._play_playlist)
        self.shelf.track_chosen.connect(self._play_track)
        self.shelf.shuffle_chosen.connect(self._shuffle_playlist)
        self.shelf.close_requested.connect(self.shelf.slide_close)
        self.playlists = {}

        # Geräteauswahl (liegt über der Seite)
        self.dev_panel = QFrame(page)
        self.dev_panel.setObjectName("devpanel")
        self.dev_panel.setStyleSheet("#devpanel { background: #0f172a; border: 2px solid #334155;"
                                     " border-radius: 14px; }")
        self.dev_layout = QVBoxLayout(self.dev_panel)
        self.dev_layout.setContentsMargins(10, 10, 10, 10)
        self.dev_panel.hide()

        self._apply_accent(self.accent)
        self.stack.addWidget(page)

    def _apply_accent(self, color):
        self.accent = QColor(color)
        top = QColor(color).darker(220)
        self.player_page.setStyleSheet(
            "#spplayer { background: qlineargradient(x1:0, y1:0, x2:0.4, y2:1,"
            f" stop:0 {top.name()}, stop:0.65 #0b1018, stop:1 #05080c); }}")
        self.kicker.setStyleSheet("font-size: 12px; font-weight: 800; letter-spacing: 2px;"
                                  f" color: {QColor(color).lighter(125).name()};")
        self.shelf.set_tint(color)

    def _shelf_rect(self):
        page = self.player_page
        return QRect(8, 50, page.width() - 16, page.height() - 58)

    def _toggle_shelf(self):
        if self.shelf.isVisible() and not self.shelf._closing:
            self.shelf.slide_close()
            return
        self.client.load_playlists()
        self.shelf.slide_open(self._shelf_rect())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        side = max(120, min(int(self.height() - 52 - 62), int(self.width() * 0.42)))
        self.cover.setFixedSize(side, side)
        if self.shelf.isVisible() and not self.shelf._closing:
            self.shelf.finish_anim()
            self.shelf.setGeometry(self._shelf_rect())

    def _draw_cover(self):
        accent = cover_accent(self.cover_pm, "#1db954") if self.cover_pm is not None else QColor("#1db954")
        self.cover.set_pixmap(self.cover_pm, accent)
        self._apply_accent(accent)

    def open(self):
        if not self.client.logged_in:
            self.client_edit.setText(self.client.client_id)
            self.stack.setCurrentWidget(self.setup_page)
            return
        self.stack.setCurrentWidget(self.player_page)
        self.client.refresh_state()
        self.client.load_playlists()

    def _api_status(self, text):
        self.error_lbl.setText("⚠ " + text if text else "")
        self.error_lbl.setVisible(bool(text))

    def _play_here(self):
        """Den Spotify-Webplayer auf dem Pi öffnen – er wird dann ein Spotify-Gerät."""
        self.window().launch_app({"name": "Spotify Webplayer", "target": SPOTIFY_CMD})
        self.window().toast("Webplayer startet – danach oben bei 🔊 „Web Player“ wählen "
                            "oder unten eine Playlist antippen")
        QTimer.singleShot(8000, self.client.load_devices)

    def show_state(self, st):
        self.here_btn.setVisible(not (st or {}).get("is_playing"))
        if not st or not st.get("item"):
            self.kicker.setText("SPOTIFY")
            self.title_lbl.setText("Gerade läuft nichts")
            self.artist_lbl.setText("Starte Spotify auf dem Handy oder PC, wähle oben bei 🔊 ein Gerät, "
                                    "oder spiele direkt auf dem Pi ab.")
            self.album_lbl.setText("")
            self.playing = False
            self.duration_ms = self.progress_ms = 0
            self.play_btn.setText("▶")
            self._set_cover("")
            dev = (st or {}).get("device") or {}
            self.device_btn.setText(f"🔈 {dev.get('name', 'Gerät')}"[:28])
            self._update_progress()
            return
        item = st["item"]
        self.shelf.set_current(((st.get("context") or {}).get("uri")) or "")
        self.shelf.set_current_track(item.get("uri", ""))
        self.kicker.setText("SPIELT GERADE" if st.get("is_playing") else "PAUSIERT")
        self.title_lbl.setText(item.get("name", ""))
        artists = item.get("artists") or []
        show = item.get("show") or {}
        self.artist_lbl.setText(", ".join(a.get("name", "") for a in artists) or show.get("name", ""))
        album = item.get("album") or {}
        self.album_lbl.setText(album.get("name", ""))
        self._set_cover(_best_image(album.get("images") or item.get("images"), 300))
        self.playing = bool(st.get("is_playing"))
        self.play_btn.setText("⏸" if self.playing else "▶")
        self.progress_ms = int(st.get("progress_ms") or 0)
        self.duration_ms = int(item.get("duration_ms") or 0)
        self.state_time = time.time()
        self.shuffle_btn.setChecked(bool(st.get("shuffle_state")))
        self.repeat_mode = st.get("repeat_state") or "off"
        self.repeat_btn.setText({"off": "🔁", "context": "🔁", "track": "🔂"}.get(self.repeat_mode, "🔁"))
        self.repeat_btn.setChecked(self.repeat_mode != "off")
        dev = st.get("device") or {}
        self.device_btn.setText(f"🔊 {dev.get('name', 'Gerät')}"[:28])
        # Handys erlauben bei Spotify meist keine Lautstärke von außen
        self.volume.setEnabled(dev.get("supports_volume", True) is not False)
        if not self._volume_busy and dev.get("volume_percent") is not None:
            self.volume.setValue(int(dev["volume_percent"]))
        self._update_progress()

    def _set_cover(self, url):
        if url == self.cover_url:
            return
        self.cover_url = url
        if not url:
            self.cover_pm = None
            self._draw_cover()
            return
        self.images.get(url, lambda pm, u=url: self._cover_loaded(u, pm))

    def _cover_loaded(self, url, pm):
        if url == self.cover_url:
            self.cover_pm = pm
            self._draw_cover()

    def _advance(self):
        if self.playing and self.isVisible():
            self._update_progress()

    def _update_progress(self):
        pos = self.progress_ms
        if self.playing:
            pos += int((time.time() - self.state_time) * 1000)
        pos = min(pos, self.duration_ms) if self.duration_ms else 0
        self.pos_lbl.setText(_fmt_ms(pos))
        self.len_lbl.setText(_fmt_ms(self.duration_ms))
        self.bar.setValue(int(1000 * pos / self.duration_ms) if self.duration_ms else 0)

    def _cycle_repeat(self):
        nxt = {"off": "context", "context": "track", "track": "off"}.get(self.repeat_mode, "off")
        self.repeat_mode = nxt
        self.client.set_repeat(nxt)

    def _volume_released(self):
        self._volume_busy = False
        self.client.set_volume(self.volume.value())

    def _show_playlists(self, items):
        self.shelf.set_items(items)
        n = len(self.shelf.items)
        self.pl_handle.setText(f"▴   Meine Playlists  ·  {n}" if n else "▴   Meine Playlists")

    def _play_playlist(self, uri):
        self.client.play_context(uri)
        self.window().toast(f"▶ {self.shelf.name_of(uri)}")
        self.shelf.set_current(uri)
        QTimer.singleShot(250, self.shelf.slide_close)

    def _shuffle_playlist(self, uri):
        self.client.shuffle_context(uri)
        self.window().toast(f"🔀 {self.shelf.name_of(uri)}")
        self.shelf.set_current(uri)
        QTimer.singleShot(250, self.shelf.slide_close)

    def _play_track(self, uri, track_uri):
        self.client.play_context(uri, track_uri)
        self.shelf.set_current(uri)
        self.shelf.set_current_track(track_uri)
        QTimer.singleShot(350, self.shelf.slide_close)

    def _open_devices(self):
        self.client.load_devices()
        while self.dev_layout.count():
            item = self.dev_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.dev_layout.addWidget(plain_label("Wird geladen …", "color: #94a3b8;"))
        w = min(420, self.width() - 40)
        self.dev_panel.setGeometry(self.width() - w - 10, 52, w, 60)
        self.dev_panel.show()
        self.dev_panel.raise_()

    def _show_devices(self, devices):
        while self.dev_layout.count():
            item = self.dev_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        title = plain_label("Wiedergeben auf …", "font-size: 17px; font-weight: 600;")
        close = touch_button("✕", 36)
        close.setFixedWidth(48)
        close.clicked.connect(self.dev_panel.hide)
        head_w = QWidget()
        hl = QHBoxLayout(head_w)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(title, 1)
        hl.addWidget(close)
        self.dev_layout.addWidget(head_w)
        icons = {"computer": "💻", "smartphone": "📱", "speaker": "🔊", "tv": "📺", "tablet": "📱"}
        if not devices:
            hint = plain_label("Kein Gerät gefunden. Öffne Spotify auf dem Handy oder starte "
                               "Raspotify (sudo systemctl start raspotify).", "color: #94a3b8;")
            hint.setWordWrap(True)
            self.dev_layout.addWidget(hint)
        for dev in devices:
            if not isinstance(dev, dict) or not dev.get("id"):
                continue
            icon = icons.get(str(dev.get("type", "")).lower(), "🔈")
            mark = "  ✓" if dev.get("is_active") else ""
            btn = touch_button(f"{icon}  {dev.get('name', '?')}{mark}", 46,
                               "text-align: left; padding-left: 14px;"
                               + (" background: #166534;" if dev.get("is_active") else ""))
            btn.clicked.connect(lambda _=False, d=dev["id"]: (self.client.transfer(d),
                                                               self.dev_panel.hide()))
            self.dev_layout.addWidget(btn)
        w = min(420, self.width() - 40)
        h = min(self.height() - 70, 70 + 52 * max(1, len(devices)))
        self.dev_panel.setGeometry(self.width() - w - 10, 52, w, h)

    def _ask_logout(self):
        self.window().overlay.ask("Spotify in TouchDeck abmelden?", "Abmelden",
                                  self.client.logout, danger=True)


# ---------------------------------------------------------------------------
# Dashboard: Live-Widgets, Docker-Seite, Bambu-Lab-Drucker
# ---------------------------------------------------------------------------

def page_bar(title, back_text="⌂ Start"):
    """Kopfleiste für Unterseiten: (Leiste, Layout, Zurück-Knopf, Titel)."""
    bar = QWidget()
    bar.setObjectName("pagebar")
    bar.setAttribute(WA_STYLED_BG, True)
    bar.setStyleSheet("#pagebar { background: #111827; }")
    h = QHBoxLayout(bar)
    h.setContentsMargins(6, 4, 6, 4)
    h.setSpacing(6)
    back = touch_button(back_text, 40, "font-weight: 600; background: #2563eb;")
    h.addWidget(back)
    lbl = plain_label(title, "font-size: 17px; font-weight: 600;")
    h.addWidget(lbl, 1)
    return bar, h, back, lbl


def read_system_stats(prev_cpu):
    """CPU, RAM, Temperatur, Speicher und Laufzeit des Pi lesen (ohne Zusatzprogramme)."""
    out = {"cpu": None, "ram": None, "temp": None, "disk": None, "uptime": None, "load": None}
    cpu_sample = prev_cpu
    try:
        with open("/proc/stat", encoding="ascii") as f:
            vals = [int(x) for x in f.readline().split()[1:]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        total = sum(vals)
        if prev_cpu:
            d_total, d_idle = total - prev_cpu[0], idle - prev_cpu[1]
            if d_total > 0:
                out["cpu"] = max(0.0, min(100.0, 100.0 * (1 - d_idle / d_total)))
        cpu_sample = (total, idle)
    except (OSError, ValueError, IndexError):
        pass
    try:
        info = {}
        with open("/proc/meminfo", encoding="ascii") as f:
            for line in f:
                key, _, rest = line.partition(":")
                info[key] = int(rest.split()[0])
        if info.get("MemTotal"):
            out["ram"] = 100.0 * (1 - info.get("MemAvailable", 0) / info["MemTotal"])
    except (OSError, ValueError, IndexError):
        pass
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", encoding="ascii") as f:
            out["temp"] = int(f.read().strip()) / 1000.0
    except (OSError, ValueError):
        pass
    try:
        du = shutil.disk_usage("/")
        out["disk"] = 100.0 * du.used / du.total
    except OSError:
        pass
    try:
        with open("/proc/uptime", encoding="ascii") as f:
            out["uptime"] = float(f.read().split()[0])
        out["load"] = os.getloadavg()[0]
    except (OSError, ValueError, IndexError):
        pass
    return out, cpu_sample


def _fmt_duration(seconds):
    seconds = int(seconds or 0)
    d, rest = divmod(seconds, 86400)
    h, rest = divmod(rest, 3600)
    m = rest // 60
    if d:
        return f"{d} T {h} Std"
    if h:
        return f"{h} Std {m} min"
    return f"{m} min"


class MiniMqtt(QObject):
    """Kleiner MQTT-Client (3.1.1, TLS) – reicht für den lokalen Bambu-Lab-Drucker."""
    connected = pyqtSignal()
    disconnected = pyqtSignal(str)
    message = pyqtSignal(str, bytes)

    MAX_BUFFER = 4 * 1024 * 1024

    def __init__(self, host, port, username, password, parent=None):
        super().__init__(parent)
        from_qt = __import__(("PyQt6" if QT6 else "PyQt5") + ".QtNetwork", fromlist=["QSslSocket"])
        self.host, self.port = host, port
        self.username, self.password = username, password
        self.client_id = "touchdeck-" + uuid.uuid4().hex[:8]
        self.sock = from_qt.QSslSocket(self)
        verify_none = _enum(from_qt.QSslSocket, "PeerVerifyMode", "VerifyNone")
        # Der Drucker hat ein eigenes Zertifikat – nur im Heimnetz erlaubt (siehe BambuPrinter)
        self.sock.setPeerVerifyMode(verify_none)
        self.sock.encrypted.connect(self._send_connect)
        self.sock.readyRead.connect(self._read)
        self.sock.disconnected.connect(lambda: self._closed("Verbindung getrennt"))
        self.sock.sslErrors.connect(lambda _errs: self.sock.ignoreSslErrors())
        err_signal = getattr(self.sock, "errorOccurred", None)
        if err_signal is not None:
            err_signal.connect(lambda _e: self._closed(self.sock.errorString()))
        self.buf = b""
        self.packet_id = 1
        self.is_open = False
        self.ping = QTimer(self)
        self.ping.timeout.connect(lambda: self._packet(0xC0, b""))
        self.connect_timeout = QTimer(self)
        self.connect_timeout.setSingleShot(True)
        self.connect_timeout.timeout.connect(lambda: self._closed("Drucker antwortet nicht"))

    @staticmethod
    def _enc_len(n):
        out = bytearray()
        while True:
            byte = n % 128
            n //= 128
            out.append(byte | (0x80 if n else 0))
            if not n:
                return bytes(out)

    @staticmethod
    def _str(text):
        data = text.encode("utf-8")
        return len(data).to_bytes(2, "big") + data

    def start(self):
        self.connect_timeout.start(10000)
        self.sock.connectToHostEncrypted(self.host, self.port)

    def stop(self):
        self.ping.stop()
        self.connect_timeout.stop()
        if self.is_open:
            self._packet(0xE0, b"")
        self.is_open = False
        self.sock.abort()

    def _packet(self, header, body):
        self.sock.write(bytes([header]) + self._enc_len(len(body)) + body)

    def _send_connect(self):
        flags = 0x02 | 0x80 | 0x40   # neue Sitzung, Benutzername, Passwort
        head = self._str("MQTT") + bytes([4, flags]) + (60).to_bytes(2, "big")
        body = self._str(self.client_id) + self._str(self.username) + self._str(self.password)
        self._packet(0x10, head + body)

    def subscribe(self, topic):
        self.packet_id = self.packet_id % 65535 + 1
        self._packet(0x82, self.packet_id.to_bytes(2, "big") + self._str(topic) + b"\x00")

    def publish(self, topic, payload):
        if self.is_open:
            self._packet(0x30, self._str(topic) + payload)

    def _read(self):
        self.buf += bytes(self.sock.readAll())
        if len(self.buf) > self.MAX_BUFFER:
            self._closed("Zu große Antwort vom Drucker")
            return
        while len(self.buf) >= 2:
            value, mult, i = 0, 1, 1
            while True:
                if i >= len(self.buf):
                    return
                byte = self.buf[i]
                value += (byte & 0x7F) * mult
                mult *= 128
                i += 1
                if not byte & 0x80:
                    break
                if i > 4:
                    self._closed("Ungültige Antwort vom Drucker")
                    return
            if len(self.buf) < i + value:
                return
            ptype, flags = self.buf[0] >> 4, self.buf[0] & 0x0F
            body = self.buf[i:i + value]
            self.buf = self.buf[i + value:]
            if ptype == 2:                       # CONNACK
                self.connect_timeout.stop()
                if len(body) >= 2 and body[1] == 0:
                    self.is_open = True
                    self.ping.start(30000)
                    self.connected.emit()
                else:
                    self._closed("Drucker hat die Anmeldung abgelehnt – Zugangscode prüfen")
                    return
            elif ptype == 3 and len(body) >= 2:  # PUBLISH
                tlen = int.from_bytes(body[:2], "big")
                topic = body[2:2 + tlen].decode("utf-8", errors="replace")
                pos = 2 + tlen
                qos = (flags >> 1) & 3
                if qos:
                    pid = body[pos:pos + 2]
                    pos += 2
                    if qos == 1:
                        self._packet(0x40, pid)  # PUBACK
                self.message.emit(topic, body[pos:])

    def _closed(self, reason):
        was = self.is_open or self.connect_timeout.isActive()
        self.is_open = False
        self.ping.stop()
        self.connect_timeout.stop()
        if was or reason:
            self.disconnected.emit(reason)
        self.sock.abort()


PRINT_CANCELLED = 0x0300400C   # „Printing was cancelled“
PRINT_STATES = {"IDLE": "Bereit", "PREPARE": "Bereitet vor", "RUNNING": "Druckt",
                "PAUSE": "Pausiert", "FINISH": "Fertig", "FAILED": "Fehler", "SLICING": "Slicen",
                "INIT": "Startet"}


def parse_printer_target(target):
    """„IP Seriennummer Zugangscode“ zerlegen und prüfen."""
    parts = (target or "").split()
    if len(parts) != 3:
        return None
    ip, serial, code = parts
    if not is_local_host(ip):
        return None   # Zugangscode niemals ins Internet schicken
    if not re.fullmatch(r"[A-Za-z0-9]{6,24}", serial) or not re.fullmatch(r"[A-Za-z0-9]{4,16}", code):
        return None
    return ip, serial.upper(), code


def parse_earnwatch_target(target):
    """„Adresse Widget-Schlüssel“ zerlegen und prüfen. Gibt (Basis-URL, Schlüssel) oder None."""
    parts = (target or "").split()
    if len(parts) != 2:
        return None
    addr, key = parts
    if "://" not in addr:
        addr = "https://" + addr
    url = QUrl(addr)
    if url.scheme() not in ("http", "https") or not url.host():
        return None
    if not is_local_host(url.host()):
        return None   # Schlüssel niemals ins Internet schicken
    if not re.fullmatch(r"ew_[A-Za-z0-9_-]{20,120}", key):
        return None
    base = f"{url.scheme()}://{url.authority()}"
    return base, key


class BambuPrinter(QObject):
    """Verbindung zu einem Bambu-Lab-Drucker im Heimnetz (lokaler MQTT, Port 8883)."""
    changed = pyqtSignal()
    command_result = pyqtSignal(str)

    def __init__(self, ip, serial, code, parent=None):
        super().__init__(parent)
        self.ip, self.serial, self.code = ip, serial, code
        self.state = {}
        self.online = False
        self.error = "Verbinde …"
        self.seq = 0
        self.last_full = 0.0
        self.mqtt = None
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self.start)

    def start(self):
        if self.mqtt is not None:
            self.mqtt.deleteLater()
        self.mqtt = MiniMqtt(self.ip, 8883, "bblp", self.code, self)
        self.mqtt.connected.connect(self._on_connected)
        self.mqtt.disconnected.connect(self._on_disconnected)
        self.mqtt.message.connect(self._on_message)
        self.mqtt.start()

    def stop(self):
        self.retry.stop()
        if self.mqtt is not None:
            self.mqtt.stop()

    def _on_connected(self):
        self.online = True
        self.error = ""
        self.mqtt.subscribe(f"device/{self.serial}/report")
        self.request_full(force=True)
        self.changed.emit()

    def _on_disconnected(self, reason):
        self.online = False
        self.error = reason or "Verbindung getrennt"
        self.changed.emit()
        self.retry.start(20000)

    def _request(self, payload):
        if self.mqtt is not None:
            self.seq += 1
            self.mqtt.publish(f"device/{self.serial}/request", json.dumps(payload).encode())

    def request_full(self, force=False):
        # A1/P1 senden sonst nur Änderungen; „pushall“ höchstens alle paar Minuten anfordern
        if force or time.time() - self.last_full > 300:
            self.last_full = time.time()
            self._request({"pushing": {"sequence_id": str(self.seq), "command": "pushall"}})

    def _on_message(self, _topic, payload):
        try:
            data = json.loads(payload.decode("utf-8", errors="replace"))
        except ValueError:
            return
        if not isinstance(data, dict):
            return
        report = data.get("print")
        if isinstance(report, dict):
            cmd = report.get("command")
            if cmd in ("pause", "resume", "stop") and report.get("result"):
                ok = str(report.get("result")).lower() == "success"
                self.command_result.emit("✓ Befehl ausgeführt" if ok else
                                         "✗ Drucker hat den Befehl abgelehnt – Entwicklermodus an?")
            new = {k: v for k, v in report.items() if k not in ("command", "sequence_id")}
            old_ams = self.state.get("ams")
            if isinstance(new.get("ams"), dict) and isinstance(old_ams, dict):
                merged = dict(old_ams)
                merged.update({k: v for k, v in new["ams"].items() if not (k == "ams" and not v)})
                new["ams"] = merged
            self.state.update(new)
            self.changed.emit()

    def command(self, cmd):
        self._request({"print": {"sequence_id": str(self.seq), "command": cmd, "param": ""}})

    def light(self, on):
        self._request({"system": {"sequence_id": str(self.seq), "command": "ledctrl",
                                  "led_node": "chamber_light", "led_mode": "on" if on else "off",
                                  "led_on_time": 500, "led_off_time": 500, "loop_times": 0,
                                  "interval_time": 0}})

    def summary(self):
        s = self.state
        gstate = str(s.get("gcode_state") or "")
        def num(key):
            try:
                return float(s.get(key))
            except (TypeError, ValueError):
                return None
        try:
            err = int(s.get("print_error") or 0)
        except (TypeError, ValueError):
            err = 0
        # Nach einem abgebrochenen Druck meldet Bambu „FAILED“ (Fehlercode 0300-400C oder 0) –
        # das ist kein echter Fehler, sondern bleibt nur bis zum nächsten Druck stehen.
        problem = gstate == "FAILED" and err not in (0, PRINT_CANCELLED)
        code = f"{err >> 16:04X}-{err & 0xFFFF:04X}" if problem else ""
        hms = [h for h in (s.get("hms") or []) if isinstance(h, dict)]
        if gstate == "FAILED":
            text = f"Fehler {code}" if problem else "Abgebrochen"
        else:
            text = PRINT_STATES.get(gstate, gstate.title() if gstate else
                                    ("Verbunden" if self.online else self.error))
        return {
            "state": gstate,
            "state_text": text,
            "problem": problem or bool(hms) and gstate not in ("FINISH", "IDLE"),
            "error_code": code, "hms": len(hms),
            "percent": num("mc_percent"),
            "remaining": num("mc_remaining_time"),
            "nozzle": num("nozzle_temper"), "nozzle_target": num("nozzle_target_temper"),
            "bed": num("bed_temper"), "bed_target": num("bed_target_temper"),
            "file": str(s.get("subtask_name") or s.get("gcode_file") or ""),
            "layer": s.get("layer_num"), "layers": s.get("total_layer_num"),
            "online": self.online, "error": self.error,
            "trays": self._trays(),
        }

    def _trays(self):
        """AMS-Spulen (und externe Spule) als Liste: Farbe, Material, aktiv."""
        ams = self.state.get("ams") if isinstance(self.state.get("ams"), dict) else {}
        now = str(ams.get("tray_now", "255"))
        out = []
        for unit in ams.get("ams") or []:
            if not isinstance(unit, dict):
                continue
            try:
                uid = int(unit.get("id", 0))
            except (TypeError, ValueError):
                uid = 0
            for tray in unit.get("tray") or []:
                if not isinstance(tray, dict):
                    continue
                try:
                    tid = int(tray.get("id", 0))
                except (TypeError, ValueError):
                    tid = 0
                color = str(tray.get("tray_color") or "")
                out.append({"color": "#" + color[:6] if len(color) >= 6 else "",
                            "type": str(tray.get("tray_type") or ""),
                            "active": now == str(uid * 4 + tid)})
        vt = self.state.get("vt_tray")
        if isinstance(vt, dict) and (vt.get("tray_type") or now == "254"):
            color = str(vt.get("tray_color") or "")
            out.append({"color": "#" + color[:6] if len(color) >= 6 else "", "type": str(vt.get("tray_type") or ""),
                        "active": now == "254", "external": True})
        return out


# ---------------------------------------------------------------------------
# Tailscale (über den Befehl „tailscale“, ohne eigenen Netzwerk-Port)
# ---------------------------------------------------------------------------

TAILSCALE_OS = {
    "linux": ("🐧", "Linux"), "windows": ("💻", "Windows"), "macos": ("💻", "macOS"),
    "ios": ("📱", "iOS"), "android": ("📱", "Android"), "tvos": ("📺", "Apple TV"),
    "freebsd": ("🖥️", "FreeBSD"), "openbsd": ("🖥️", "OpenBSD"),
}
TAILSCALE_STATES = {
    "Running": "Verbunden", "Stopped": "Getrennt", "NeedsLogin": "Anmeldung nötig",
    "NeedsMachineAuth": "Wartet auf Freigabe", "Starting": "Startet …", "NoState": "Startet …",
}
TAILSCALE_COLORS = {"Running": "#22c55e", "Stopped": "#ef4444", "NeedsLogin": "#f59e0b",
                    "NeedsMachineAuth": "#f59e0b"}


def _ts_time(text):
    """Zeitangabe aus „tailscale status“ (RFC 3339) – None, wenn unbekannt."""
    text = str(text or "")
    if not text or text.startswith("0001-"):
        return None
    text = re.sub(r"(\.\d{6})\d+", r"\1", text.replace("Z", "+00:00"))
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _ago(dt):
    if dt is None:
        return ""
    secs = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())
    if secs < 120:
        return "gerade eben"
    if secs < 3600:
        return f"vor {int(secs // 60)} Min."
    if secs < 86400:
        return f"vor {int(secs // 3600)} Std."
    days = int(secs // 86400)
    return "vor 1 Tag" if days == 1 else f"vor {days} Tagen"


def _ts_node(p):
    ips = [str(x) for x in (p.get("TailscaleIPs") or []) if x]
    ip4 = next((x for x in ips if "." in x), ips[0] if ips else "")
    dns = str(p.get("DNSName") or "").rstrip(".")
    host = str(p.get("HostName") or "")
    return {
        "id": str(p.get("ID") or ""), "name": (dns.split(".")[0] if dns else "") or host or ip4 or "?",
        "host": host, "dns": dns, "ip": ip4, "os": str(p.get("OS") or ""),
        "online": bool(p.get("Online")), "active": bool(p.get("Active")),
        "exit_node": bool(p.get("ExitNode")), "exit_option": bool(p.get("ExitNodeOption")),
        "relay": str(p.get("Relay") or ""), "cur_addr": str(p.get("CurAddr") or ""),
        "last_seen": _ts_time(p.get("LastSeen")),
    }


def parse_tailscale_status(text, err=""):
    """Ausgabe von „tailscale status --json“ in ein einfaches dict übersetzen."""
    st = {"installed": True, "ok": False, "state": "", "error": "", "self": {}, "tailnet": "",
          "peers": [], "exit_node": "", "auth_url": "", "time": time.time()}
    try:
        js = json.loads(text) if text and text.strip() else None
    except ValueError:
        js = None
    if not isinstance(js, dict):
        low = (err or "").lower()
        if "doesn't appear to be running" in low or "failed to connect" in low or "connection refused" in low:
            st["error"] = "Der Tailscale-Dienst läuft nicht"
        else:
            lines = [x for x in (err or "").splitlines() if x.strip()]
            st["error"] = lines[-1][:120] if lines else "Keine Antwort von Tailscale"
        return st
    st["ok"] = True
    st["state"] = str(js.get("BackendState") or "")
    url = str(js.get("AuthURL") or "")
    st["auth_url"] = url if url.startswith("https://") else ""
    tailnet = js.get("CurrentTailnet")
    st["tailnet"] = str(tailnet.get("Name") or "") if isinstance(tailnet, dict) else ""
    me = js.get("Self")
    st["self"] = _ts_node(me if isinstance(me, dict) else {})
    if not st["self"]["ip"]:
        ips = [str(x) for x in (js.get("TailscaleIPs") or [])]
        st["self"]["ip"] = next((x for x in ips if "." in x), "")
    peers = js.get("Peer")
    if isinstance(peers, dict):
        for peer in peers.values():
            if isinstance(peer, dict) and not peer.get("Location"):   # Mullvad-Exit-Nodes weglassen
                st["peers"].append(_ts_node(peer))
    if st["state"] != "Running":
        for node in st["peers"]:       # getrennt: alte Online-Angaben nicht anzeigen
            node["online"] = False
    st["peers"].sort(key=lambda n: (not n["online"], n["name"].lower()))
    st["exit_node"] = next((n["name"] for n in st["peers"] if n["exit_node"]), "")
    return st


def tailscale_summary(st):
    """Kurzfassung für die Kachel: (Hauptwert, Zusatz, Alarm)."""
    if not st.get("installed"):
        return "–", "nicht installiert", False
    if not st.get("time"):
        return "…", "wird geladen", False
    if not st.get("ok"):
        return "–", st.get("error") or "keine Verbindung", True
    state = st.get("state")
    if state == "Running":
        peers = st.get("peers", [])
        online = sum(1 for p in peers if p["online"])
        extra = f"über {st['exit_node']}" if st.get("exit_node") else (st.get("self") or {}).get("ip", "")
        return f"{online} / {len(peers)}", "online" + (f" · {extra}" if extra else ""), False
    if state == "Stopped":
        return "Aus", "getrennt – antippen", True
    if state == "NeedsLogin":
        return "Anmelden", "antippen zum Anmelden", True
    if state == "NeedsMachineAuth":
        return "Warten", "Freigabe in der Tailscale-Verwaltung", True
    return "…", "startet", False


def describe_ping(out):
    """„pong from pc (100.64.0.3) via DERP(fra) in 32ms“ → „32 ms · über Relay fra“."""
    m = re.search(r"pong from \S+ \([^)]*\) via (\S+) in ([\d.]+)\s*ms", out or "")
    if not m:
        lines = [x for x in (out or "").splitlines() if x.strip()]
        last = lines[-1] if lines else ""
        if not last or "timeout" in last.lower() or "no reply" in last.lower():
            return "keine Antwort"
        return last[:90]
    via, ms = m.group(1), float(m.group(2))
    how = f"über Relay {via[5:].rstrip(')')}" if via.startswith("DERP(") else "direkte Verbindung"
    return f"{ms:.0f} ms · {how}"


def qr_pixmap(text, size, parent, callback):
    """QR-Code als Bild (mit dem Programm qrencode); callback(QPixmap oder None)."""
    if not shutil.which("qrencode") or not text.startswith("https://") or len(text) > 400:
        callback(None)
        return
    proc = QProcess(parent)

    def finished(*_a):
        pm = QPixmap()
        ok = pm.loadFromData(bytes(proc.readAllStandardOutput()), "PNG")
        proc.deleteLater()
        callback(pm.scaled(size, size, KEEP_ASPECT, FAST) if ok and not pm.isNull() else None)

    proc.finished.connect(finished)
    proc.errorOccurred.connect(lambda e: e == FAILED_TO_START and (proc.deleteLater(), callback(None)))
    proc.start("qrencode", ["-t", "PNG", "-o", "-", "-s", "8", "-m", "2", text])


class TailscaleService(QObject):
    """Tailscale: Zustand lesen, verbinden, trennen, Exit-Node, Ping, Anmelden."""
    changed = pyqtSignal(dict)
    message = pyqtSignal(str)
    login_url = pyqtSignal(str)        # Anmelde-Adresse, "" = Anmeldung vorbei

    def __init__(self, parent=None):
        super().__init__(parent)
        self.status = {"installed": bool(shutil.which("tailscale")), "ok": False, "state": "",
                       "error": "", "self": {}, "tailnet": "", "peers": [], "exit_node": "",
                       "auth_url": "", "time": 0}
        self._proc = None
        self._login = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)

    def set_interval(self, ms):
        """Wie oft der Zustand abgefragt wird (0 = gar nicht)."""
        if ms <= 0:
            self.timer.stop()
            return
        if not self.timer.isActive() or self.timer.interval() != ms:
            self.timer.start(ms)
        if time.time() - self.status.get("time", 0) > ms / 1000:
            QTimer.singleShot(50, self.refresh)

    def _publish(self, st):
        self.status = st
        self.changed.emit(st)

    def refresh(self):
        if self._proc is not None:
            return
        if not shutil.which("tailscale"):
            self._publish(dict(self.status, installed=False, ok=False, time=time.time()))
            return
        proc = QProcess(self)
        self._proc = proc

        def finished(*_a):
            if self._proc is not proc:
                return
            self._proc = None
            out = bytes(proc.readAllStandardOutput()).decode("utf-8", errors="replace")
            err = bytes(proc.readAllStandardError()).decode("utf-8", errors="replace")
            proc.deleteLater()
            self._publish(parse_tailscale_status(out, err))

        def failed(e):
            if e == FAILED_TO_START and self._proc is proc:
                self._proc = None
                proc.deleteLater()
                self._publish(dict(self.status, installed=False, ok=False, time=time.time()))

        def give_up():
            if self._proc is proc:
                proc.kill()

        proc.finished.connect(finished)
        proc.errorOccurred.connect(failed)
        proc.start("tailscale", ["status", "--json"])
        QTimer.singleShot(10000, give_up)

    @staticmethod
    def explain(out):
        low = (out or "").lower()
        if "access denied" in low or "permission denied" in low or "use 'sudo" in low:
            user = os.environ.get("USER") or "$USER"
            return f"✗ Keine Berechtigung – einmal im Terminal: sudo tailscale set --operator={user}"
        lines = [x for x in (out or "").splitlines() if x.strip()]
        return "✗ Tailscale: " + (lines[-1][:100] if lines else "Fehler")

    def _run(self, args, ok_text):
        proc = QProcess(self)
        proc.setProcessChannelMode(MERGED_CHANNELS)

        def finished(*_a):
            ok = proc.exitStatus() == NORMAL_EXIT and proc.exitCode() == 0
            out = bytes(proc.readAll()).decode("utf-8", errors="replace").strip()
            proc.deleteLater()
            self.message.emit(ok_text if ok else self.explain(out))
            QTimer.singleShot(400, self.refresh)

        def failed(e):
            if e == FAILED_TO_START:
                proc.deleteLater()
                self.message.emit("Tailscale ist nicht installiert")

        proc.finished.connect(finished)
        proc.errorOccurred.connect(failed)
        proc.start("tailscale", args)

    def bring_up(self):
        if self.status.get("state") == "NeedsLogin":
            self.login()
        else:
            self._run(["up"], "✓ Tailscale verbunden")

    def bring_down(self):
        self._run(["down"], "Tailscale getrennt")

    def set_exit_node(self, node):
        """node = Gerät aus status["peers"] oder None (Exit-Node aus)."""
        if node is None:
            self._run(["set", "--exit-node="], "Exit-Node aus – das Internet geht wieder direkt raus")
            return
        try:
            ip = str(ipaddress.ip_address(node.get("ip", "")))
        except ValueError:
            self.message.emit("Dieses Gerät hat keine gültige Tailscale-Adresse")
            return
        # LAN-Zugriff behalten, sonst wären Portainer, Proxmox & Co. im Heimnetz weg
        self._run(["set", f"--exit-node={ip}", "--exit-node-allow-lan-access=true"],
                  f"✓ Das Internet läuft jetzt über {node.get('name', ip)}")

    def ping(self, node, callback):
        try:
            ip = str(ipaddress.ip_address(node.get("ip", "")))
        except ValueError:
            callback("keine gültige Adresse")
            return
        proc = QProcess(self)
        proc.setProcessChannelMode(MERGED_CHANNELS)

        def finished(*_a):
            out = bytes(proc.readAll()).decode("utf-8", errors="replace")
            proc.deleteLater()
            callback(describe_ping(out) if "access denied" not in out.lower() else self.explain(out))

        proc.finished.connect(finished)
        proc.errorOccurred.connect(lambda e: e == FAILED_TO_START and (proc.deleteLater(),
                                                                       callback("Tailscale fehlt")))
        proc.start("tailscale", ["ping", "-c", "1", "--timeout=5s", ip])

    def login(self):
        """„tailscale up“ starten und die Anmelde-Adresse weitergeben (für den QR-Code)."""
        if self._login is not None:
            if self.status.get("auth_url"):
                self.login_url.emit(self.status["auth_url"])
            return
        proc = QProcess(self)
        proc.setProcessChannelMode(MERGED_CHANNELS)
        self._login = proc
        buf = []

        def read():
            buf.append(bytes(proc.readAll()).decode("utf-8", errors="replace"))
            m = re.search(r"(https://\S+)\s", "".join(buf))
            if m and len(m.group(1)) < 400:
                self.login_url.emit(m.group(1))

        def finished(*_a):
            if self._login is proc:
                self._login = None
            ok = proc.exitStatus() == NORMAL_EXIT and proc.exitCode() == 0
            buf.append(bytes(proc.readAll()).decode("utf-8", errors="replace"))
            proc.deleteLater()
            self.login_url.emit("")
            if ok:
                self.message.emit("✓ Tailscale angemeldet und verbunden")
            elif proc.exitStatus() == NORMAL_EXIT:
                self.message.emit(self.explain("".join(buf)))
            QTimer.singleShot(400, self.refresh)

        def failed(e):
            if e == FAILED_TO_START:
                self._login = None
                proc.deleteLater()
                self.message.emit("Tailscale ist nicht installiert")

        proc.readyRead.connect(read)
        proc.finished.connect(finished)
        proc.errorOccurred.connect(failed)
        proc.start("tailscale", ["up"])
        self.message.emit("Anmeldung wird vorbereitet …")
        QTimer.singleShot(600000, self.cancel_login)        # nach 10 Minuten aufgeben

    def cancel_login(self):
        if self._login is not None:
            self._login.kill()

    def shutdown(self):
        self.timer.stop()
        self.cancel_login()


def claude_main_session(claude):
    """Die wichtigste Sitzung: wartende/arbeitende zuerst, sonst die zuletzt aktive."""
    sessions = list(((claude or {}).get("sessions") or {}).values())
    if not sessions:
        return {}
    rank = {"waiting": 0, "working": 1}
    return sorted(sessions, key=lambda v: (rank.get(v.get("state"), 2), -v.get("seen", 0)))[0]


def claude_state_text(sess):
    st = (sess or {}).get("state")
    now = time.time()
    if st == "working" and sess.get("since"):
        return f"arbeitet seit {max(1, int((now - sess['since']) // 60))} min" if now - sess["since"] >= 60 \
            else "arbeitet …"
    if st == "waiting":
        return "wartet auf dich"
    if st == "done" and sess.get("done"):
        took = sess.get("took")
        return "fertig " + _fmt_ago(sess["done"]) + (f" (nach {max(1, int(took // 60))} min)" if took and took >= 60 else "")
    if st == "ended":
        return "Sitzung beendet"
    return ""


CLAUDE_PORT = int(os.environ.get("TOUCHDECK_CLAUDE_PORT", "8791"))
CLAUDE_TOKEN_FILE = os.path.join(CONFIG_DIR, "claude.token")


def claude_token():
    """Geheimer Schlüssel, mit dem Claude Code auf dem Mac Werte schicken darf (wird einmal erzeugt)."""
    try:
        with open(CLAUDE_TOKEN_FILE, encoding="utf-8") as f:
            tok = f.read().strip()
        if len(tok) >= 24:
            return tok
    except OSError:
        pass
    tok = base64.urlsafe_b64encode(os.urandom(30)).decode().rstrip("=")
    try:
        private_dir(CONFIG_DIR)
        fd = os.open(CLAUDE_TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(tok + "\n")
    except OSError:
        pass
    return tok


class ClaudeReceiver(QObject):
    """Nimmt Statuszeile und Hooks von Claude Code an (HTTP-POST, nur Heimnetz/Tailscale, mit Schlüssel)."""
    received = pyqtSignal(str, object)      # ("status" | "hook", JSON)
    MAX_BODY = 64 * 1024

    def __init__(self, parent=None):
        super().__init__(parent)
        self.server = None
        self.token = ""

    def start(self):
        if self.server is not None and self.server.isListening():
            return True
        self.token = claude_token()
        self.server = QTcpServer(self)
        self.server.newConnection.connect(self._accept)
        any_addr = getattr(QHostAddress, "SpecialAddress", QHostAddress).Any
        return self.server.listen(QHostAddress(any_addr), CLAUDE_PORT)

    def stop(self):
        if self.server is not None:
            self.server.close()
            self.server.deleteLater()
            self.server = None

    MAX_CONNECTIONS = 8

    def _accept(self):
        while self.server is not None and self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            peer = sock.peerAddress().toString().replace("::ffff:", "")
            self.open = [s for s in getattr(self, "open", []) if alive(s) and s.state() != UNCONNECTED]
            if not is_local_host(peer) or len(self.open) >= self.MAX_CONNECTIONS:
                sock.abort()                     # nur Heimnetz/Tailscale, und nicht zu viele auf einmal
                sock.deleteLater()
                continue
            self.open.append(sock)
            buf = bytearray()
            sock.readyRead.connect(lambda s=sock, b=buf: self._read(s, b))
            sock.disconnected.connect(sock.deleteLater)
            QTimer.singleShot(5000, lambda s=sock: alive(s) and s.abort())

    def _reply(self, sock, code, text):
        sock.write(f"HTTP/1.1 {code} {text}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
        sock.disconnectFromHost()

    def _read(self, sock, buf):
        buf += bytes(sock.readAll())
        if len(buf) > self.MAX_BODY + 8192:
            self._reply(sock, 413, "Too Large")
            return
        head_end = buf.find(b"\r\n\r\n")
        if head_end < 0:
            return
        head = buf[:head_end].decode("latin-1", errors="replace").split("\r\n")
        parts = head[0].split()
        headers = {}
        for line in head[1:]:
            k, _, v = line.partition(":")
            headers[k.strip().lower()] = v.strip()
        try:
            length = int(headers.get("content-length", "0"))
        except ValueError:
            length = -1
        if length < 0 or length > self.MAX_BODY:
            self._reply(sock, 400, "Bad Request")
            return
        body = bytes(buf[head_end + 4:])
        if len(body) < length:
            return                               # Rest kommt noch
        auth = headers.get("authorization", "")
        tok = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not self.token or not hmac.compare_digest(tok.encode(), self.token.encode()):
            self._reply(sock, 401, "Unauthorized")
            return
        if len(parts) < 2 or parts[0] != "POST" or parts[1] not in ("/claude/status", "/claude/hook"):
            self._reply(sock, 404, "Not Found")
            return
        try:
            data = json.loads(body[:length].decode("utf-8"))
        except ValueError:
            data = None
        if not isinstance(data, dict):
            self._reply(sock, 400, "Bad Request")
            return
        self._reply(sock, 204, "No Content")
        self.received.emit(parts[1].rsplit("/", 1)[-1], data)


def _fmt_until(ts):
    """„in 2 Std 10 min“ / „Do 14:00“ bis zu einem Zeitpunkt."""
    rest = ts - time.time()
    if rest <= 0:
        return "jetzt"
    if rest < 20 * 3600:
        h, m = divmod(int(rest // 60), 60)
        return f"{h} Std {m} min" if h else f"{m} min"
    dt = datetime.fromtimestamp(ts)
    return f"{WEEKDAYS[dt.weekday()][:2]} {dt:%H:%M}"


def _fmt_ago(ts):
    rest = int(time.time() - ts)
    if rest < 60:
        return "gerade eben"
    if rest < 3600:
        return f"vor {rest // 60} min"
    if rest < 86400:
        return f"vor {rest // 3600} Std"
    return f"vor {rest // 86400} T"


class WidgetHub(QObject):
    """Holt die Live-Daten für alle Widgets und schreibt sie in die Kacheln."""
    printer_changed = pyqtSignal(str)

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.values = {}
        self.nam = QNetworkAccessManager(self)
        if hasattr(self.nam, "setRedirectPolicy"):
            self.nam.setRedirectPolicy(REDIRECT_POLICY)
        self.cpu_prev = None
        self.stats = {}
        self.timers = {}
        self.printers = {}
        self.docker = {}
        self.weather_time = {}
        self.earn_time = {}
        self.earn = {}
        self.claude = {"limits": {}, "sessions": {}, "updated": 0}
        try:
            with open(os.path.join(CACHE_DIR, "claude.json"), encoding="utf-8") as f:
                old = json.load(f)
            if isinstance(old, dict):
                self.claude.update({k: old[k] for k in ("limits", "sessions", "updated") if k in old})
        except (OSError, ValueError):
            pass
        self.claude_rx = ClaudeReceiver(self)
        self.claude_rx.received.connect(self._claude_in)
        self.geo = {}
        self.visible = False
        self._busy = set()
        try:
            with open(os.path.join(CACHE_DIR, "geo.json"), encoding="utf-8") as f:
                self.geo = json.load(f)
        except (OSError, ValueError):
            self.geo = {}

        self.fast = QTimer(self)
        self.fast.timeout.connect(self._tick_fast)
        self.fast.start(1000)
        self.slow = QTimer(self)
        self.slow.timeout.connect(self._tick_slow)
        self.win.home.rebuilt.connect(self.reapply)
        self.win.tailscale.changed.connect(self._show_tailscale)

    # -- allgemein ---------------------------------------------------------

    def buttons(self, typ):
        return [b for b in self.win.cfg.get("buttons", []) if b.get("type") == typ]

    def set(self, bid, main, sub="", alert=None, icon=None):
        self.values[bid] = (main, sub, alert, icon)
        tile = self.win.home.tiles.get(bid)
        if tile is not None:
            tile.set_live(main, sub, alert, icon)
            if hasattr(tile, "set_earn"):
                tile.set_earn(self.earn.get(bid))
            if hasattr(tile, "set_printer") and bid in self.printers:
                tile.set_printer(self.printers[bid].summary())
            if hasattr(tile, "set_claude"):
                tile.set_claude(self.claude)

    def reapply(self):
        for btn in self.win.cfg.get("buttons", []):
            if btn.get("type") not in WIDGET_TYPES:
                continue
            value = self.values.get(btn.get("id"))
            tile = self.win.home.tiles.get(btn.get("id"))
            if tile is None:
                continue
            if value is None:
                tile.set_live(btn.get("name", ""), "…")
            else:
                tile.set_live(*value)
            if hasattr(tile, "set_earn"):
                tile.set_earn(self.earn.get(btn.get("id")))
            if hasattr(tile, "set_printer") and btn.get("id") in self.printers:
                tile.set_printer(self.printers[btn["id"]].summary())
            if hasattr(tile, "set_claude"):
                tile.set_claude(self.claude)
        self._tick_fast(force=True)

    def set_visible(self, on):
        """Nur messen und abfragen, solange die Startseite zu sehen ist."""
        self.visible = on
        if on:
            self.slow.start(30000)
            self._tick_fast(force=True)
            QTimer.singleShot(200, self._tick_slow)
        else:
            self.slow.stop()

    def sync(self):
        """Nach Änderungen an den Buttons: Drucker-Verbindungen anpassen."""
        wanted = {}
        for btn in self.buttons("printer"):
            parsed = parse_printer_target(btn.get("target"))
            if parsed:
                wanted[btn["id"]] = parsed
        for bid in list(self.printers):
            printer = self.printers[bid]
            if wanted.get(bid) != (printer.ip, printer.serial, printer.code):
                printer.stop()
                printer.deleteLater()
                del self.printers[bid]
        for bid, (ip, serial, code) in wanted.items():
            if bid not in self.printers:
                printer = BambuPrinter(ip, serial, code, self)
                printer.changed.connect(lambda b=bid: self._printer_update(b))
                printer.command_result.connect(self.win.toast)
                self.printers[bid] = printer
                printer.start()
        for btn in self.buttons("printer"):
            if btn["id"] not in wanted:
                self.set(btn["id"], btn.get("name", ""), "Ziel: IP Seriennummer Zugangscode", alert=True)
        known = {b.get("id") for b in self.win.cfg.get("buttons", [])}
        for bid in list(self.values):
            if bid not in known:
                del self.values[bid]
        self.weather_time.clear()
        self.earn_time.clear()
        if self.buttons("tailscale"):
            self._show_tailscale(self.win.tailscale.status)
        if self.buttons("claude"):
            if not self.claude_rx.start():
                for btn in self.buttons("claude"):
                    self.set(btn["id"], "Claude", f"Port {CLAUDE_PORT} belegt", alert=True)
            self._show_claude()
        else:
            self.claude_rx.stop()
        if self.visible:
            QTimer.singleShot(100, self._tick_slow)

    def shutdown(self):
        for printer in self.printers.values():
            printer.stop()
        self.claude_rx.stop()

    # -- Claude (Claude Code auf dem Mac) ------------------------------------

    def _claude_in(self, kind, data):
        now = time.time()
        sid = str(data.get("session_id") or "?")[:64]
        sess = self.claude["sessions"].setdefault(sid, {})
        sess["seen"] = now
        if kind == "status":
            rl = data.get("rate_limits") if isinstance(data.get("rate_limits"), dict) else {}
            for key in ("five_hour", "seven_day"):
                w = rl.get(key)
                if isinstance(w, dict) and w.get("used_percentage") is not None:
                    try:
                        pct = float(w["used_percentage"])
                        reset = float(w.get("resets_at") or 0)
                    except (TypeError, ValueError, OverflowError):
                        continue
                    if not (0 <= pct <= 1000) or pct != pct:
                        continue                          # Unsinn (auch NaN) ignorieren
                    if not (now - 86400 < reset < now + 31 * 86400):
                        reset = 0                         # unplausibler Zeitpunkt: weglassen
                    self.claude["limits"][key] = {"pct": pct, "reset": reset}
            model = data.get("model") if isinstance(data.get("model"), dict) else {}
            ws = data.get("workspace") if isinstance(data.get("workspace"), dict) else {}
            cost = data.get("cost") if isinstance(data.get("cost"), dict) else {}
            sess["model"] = str(model.get("display_name") or "")[:40]
            sess["project"] = os.path.basename(str(ws.get("current_dir") or data.get("cwd") or ""))[:40]
            try:
                sess["cost"] = float(cost.get("total_cost_usd") or 0)
            except (TypeError, ValueError):
                pass
            sess.setdefault("state", "idle")
        else:
            event = str(data.get("hook_event_name") or "")
            if data.get("cwd"):
                sess["project"] = os.path.basename(str(data["cwd"]))[:40]
            if event == "UserPromptSubmit":
                sess["state"], sess["since"] = "working", now
            elif event == "Notification":
                sess["state"] = "waiting"
            elif event == "Stop":
                if sess.get("state") in ("working", "waiting") and sess.get("since"):
                    sess["took"] = now - sess["since"]      # ganze Aufgabe, auch mit Rückfragen
                sess["state"], sess["done"] = "done", now
            elif event == "SessionEnd":
                sess["state"] = "ended"
        self.claude["updated"] = now
        # alte Sitzungen vergessen (älter als 1 Tag), höchstens 20 behalten
        sessions = self.claude["sessions"]
        for k in [k for k, v in sessions.items() if now - v.get("seen", 0) > 86400]:
            del sessions[k]
        for k in sorted(sessions, key=lambda k: sessions[k].get("seen", 0))[:-20]:
            del sessions[k]
        try:
            private_dir(CACHE_DIR)
            with open(os.path.join(CACHE_DIR, "claude.json"), "w", encoding="utf-8") as f:
                json.dump(self.claude, f)
        except OSError:
            pass
        self._show_claude()

    def claude_session(self):
        return claude_main_session(self.claude)

    def _show_claude(self):
        lim = self.claude["limits"]
        five = lim.get("five_hour", {})
        main = f"{five['pct']:.0f} %" if five else "Claude"
        sub = claude_state_text(self.claude_session()) or "wartet auf Daten vom Mac"
        for btn in self.buttons("claude"):
            self.set(btn["id"], main, sub, alert=bool(five and five.get("pct", 0) >= 90))

    def claude_text(self):
        lim = self.claude["limits"]
        parts = []
        for key, label in (("five_hour", "5 Std"), ("seven_day", "Woche")):
            w = lim.get(key)
            if w:
                parts.append(f"{label} {w['pct']:.0f} % (zurück {_fmt_until(w['reset'])})")
        sess = self.claude_session()
        st = claude_state_text(sess)
        if st:
            parts.append(st + (f" · {sess['project']}" if sess.get("project") else ""))
        if self.claude.get("updated"):
            parts.append(f"aktualisiert {_fmt_ago(self.claude['updated'])}")
        return "✳️ " + " · ".join(parts) if parts else \
            "✳️ Noch keine Daten – auf dem Mac claude/install-mac.sh ausführen (siehe README)"

    # ------------------------------------------------------------------------

    def _tick_fast(self, force=False):
        now = time.time()
        for btn in self.buttons("timer"):
            self._show_timer(btn, now)
        if not (self.visible or force):
            return
        for btn in self.buttons("clock"):
            dt = datetime.now()
            self.set(btn["id"], dt.strftime("%H:%M"),
                     f"{WEEKDAYS[dt.weekday()]}, {dt.day}. {MONTHS[dt.month - 1]}", icon="")
        if self.buttons("claude") and (force or int(now) % 20 == 0):
            self._show_claude()
        if self.buttons("stats") and (force or int(now) % 3 == 0):
            self.stats, self.cpu_prev = read_system_stats(self.cpu_prev)
            for btn in self.buttons("stats"):
                self._show_stats(btn)

    def _tick_slow(self):
        for btn in self.buttons("check"):
            self.check(btn)
        targets = {b.get("target", "") for b in self.buttons("docker")}
        for target in targets:
            self.refresh_docker(target)
        for btn in self.buttons("weather"):
            if time.time() - self.weather_time.get(btn["id"], 0) > 600:
                self.refresh_weather(btn)
        for btn in self.buttons("earnwatch"):
            if time.time() - self.earn_time.get(btn["id"], 0) > 55:
                self.refresh_earnwatch(btn)

    # -- Tailscale ---------------------------------------------------------

    def _show_tailscale(self, st):
        main, sub, alert = tailscale_summary(st)
        for btn in self.buttons("tailscale"):
            self.set(btn["id"], main, sub, alert=alert)

    # -- Pi-Status ---------------------------------------------------------

    def _show_stats(self, btn):
        st = self.stats
        temp, cpu, ram, disk = st.get("temp"), st.get("cpu"), st.get("ram"), st.get("disk")
        parts = []
        if cpu is not None:
            parts.append(f"CPU {cpu:.0f} %")
        if ram is not None:
            parts.append(f"RAM {ram:.0f} %")
        if disk is not None:
            parts.append(f"SD {disk:.0f} %")
        if temp is not None:
            main = f"{temp:.0f} °C"
        elif cpu is not None:
            main = f"CPU {cpu:.0f} %"
            parts = parts[1:]
        else:
            main = "…"
        hot = (temp or 0) >= 75 or (disk or 0) >= 95
        self.set(btn["id"], main, " · ".join(parts), alert=hot)

    def stats_text(self):
        st = self.stats
        lines = []
        if st.get("temp") is not None:
            lines.append(f"Temperatur {st['temp']:.1f} °C")
        if st.get("cpu") is not None:
            lines.append(f"CPU {st['cpu']:.0f} %")
        if st.get("load") is not None:
            lines.append(f"Last {st['load']:.2f}")
        if st.get("ram") is not None:
            lines.append(f"RAM {st['ram']:.0f} %")
        if st.get("disk") is not None:
            lines.append(f"Speicher {st['disk']:.0f} % belegt")
        if st.get("uptime") is not None:
            lines.append(f"läuft seit {_fmt_duration(st['uptime'])}")
        return " · ".join(lines) or "Keine Werte"

    # -- Erreichbarkeit ----------------------------------------------------

    def check(self, btn):
        bid = btn["id"]
        if bid in self._busy:
            return
        target = (btn.get("target") or "").strip()
        name = btn.get("name", "")
        start = time.time()

        def done(ok, detail=""):
            self._busy.discard(bid)
            ms = int((time.time() - start) * 1000)
            if ok:
                self.set(bid, name, f"✓ online · {ms} ms", alert=False)
            else:
                self.set(bid, name, "✗ nicht erreichbar" + (f" ({detail})" if detail else ""), alert=True)

        self._busy.add(bid)
        if "://" in target:
            url = QUrl(normalize_url(target))
            req = QNetworkRequest(url)
            reply = self.nam.head(req)
            host = url.host()
            reply.sslErrors.connect(lambda _e, r=reply: is_local_host(host) and r.ignoreSslErrors())
            finished = {"done": False}

            def on_finished(r=reply):
                if finished["done"]:
                    return
                finished["done"] = True
                status = r.attribute(HTTP_STATUS_ATTR)
                r.deleteLater()
                done(status is not None, "" if status is not None else "keine Antwort")

            reply.finished.connect(on_finished)
            QTimer.singleShot(6000, lambda r=reply: (not finished["done"]) and r.abort())
        else:
            host, _, port = target.rpartition(":")
            if not host or not port.isdigit():
                self._busy.discard(bid)
                self.set(bid, name, "Ziel: http://… oder IP:Port", alert=True)
                return
            sock = QTcpSocket(self)
            state = {"done": False}

            def finish(ok, detail=""):
                if state["done"]:
                    return
                state["done"] = True
                sock.abort()
                sock.deleteLater()
                done(ok, detail)

            sock.connected.connect(lambda: finish(True))
            err = getattr(sock, "errorOccurred", None)
            if err is not None:
                err.connect(lambda _e: finish(False))
            sock.connectToHost(host.strip("[]"), int(port))
            QTimer.singleShot(4000, lambda: finish(False, "Zeitüberschreitung"))

    # -- Docker -------------------------------------------------------------

    def docker_env(self, target):
        env = QProcessEnvironment.systemEnvironment()
        env.remove("QTWEBENGINE_CHROMIUM_FLAGS")
        if target:
            env.insert("DOCKER_HOST", target)
        return env

    def refresh_docker(self, target, callback=None):
        key = "docker:" + target
        if key in self._busy:
            return
        self._busy.add(key)
        proc = QProcess(self)
        proc.setProcessEnvironment(self.docker_env(target))

        def finished(*_a):
            self._busy.discard(key)
            out = bytes(proc.readAllStandardOutput()).decode("utf-8", errors="replace")
            err = bytes(proc.readAllStandardError()).decode("utf-8", errors="replace").strip()
            containers = []
            for line in out.splitlines():
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict):
                    containers.append(item)
            ok = proc.exitStatus() == NORMAL_EXIT and proc.exitCode() == 0
            self.docker[target] = {"ok": ok, "containers": containers,
                                   "error": err.splitlines()[-1] if err else ""}
            proc.deleteLater()
            self._show_docker(target)
            if callback:
                callback(self.docker[target])

        def failed(e):
            if e == FAILED_TO_START:
                self._busy.discard(key)
                self.docker[target] = {"ok": False, "containers": [],
                                       "error": "Docker ist nicht installiert"}
                proc.deleteLater()
                self._show_docker(target)
                if callback:
                    callback(self.docker[target])

        proc.finished.connect(finished)
        proc.errorOccurred.connect(failed)
        proc.start("docker", ["ps", "-a", "--format", "{{json .}}"])
        # Zeitlimit hängt am Prozess: wird er gelöscht, verschwindet auch das Zeitlimit
        limit = QTimer(proc)
        limit.setSingleShot(True)
        limit.timeout.connect(lambda: alive(proc) and proc.state() != NOT_RUNNING and proc.kill())
        limit.start(20000)

    def _show_docker(self, target):
        info = self.docker.get(target, {})
        conts = info.get("containers", [])
        running = sum(1 for c in conts if str(c.get("State", "")).lower() == "running")
        trouble = any(str(c.get("State", "")).lower() == "restarting"
                      or "unhealthy" in str(c.get("Status", "")).lower() for c in conts)
        for btn in self.buttons("docker"):
            if btn.get("target", "") != target:
                continue
            if not info.get("ok"):
                hint = info.get("error", "")
                if "permission denied" in hint.lower():
                    hint = "keine Berechtigung – neu anmelden"
                self.set(btn["id"], "–", hint[:60] or "Docker nicht erreichbar", alert=True)
            else:
                self.set(btn["id"], f"{running} / {len(conts)}",
                         "Container laufen" + (" · ⚠ Problem" if trouble else ""), alert=trouble)

    # -- Wetter --------------------------------------------------------------

    def weather_for(self, city, callback):
        """Aktuelles Wetter mit Höchst-/Tiefstwert; callback(dict) oder callback(None)."""
        city = (city or "").strip() or "Rostock"
        geo = self.geo.get(city.lower())
        if geo is None:
            url = WEATHER_GEO + "?" + urlencode({"name": city, "count": 1, "language": "de",
                                                  "format": "json"})
            reply = self.nam.get(QNetworkRequest(QUrl(url)))

            def geo_done(r=reply):
                data = bytes(r.readAll())
                r.deleteLater()
                try:
                    first = (json.loads(data.decode("utf-8")).get("results") or [])[0]
                    self.geo[city.lower()] = [float(first["latitude"]), float(first["longitude"]),
                                              str(first.get("name", city))]
                except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                    callback(None)
                    return
                try:
                    private_dir(CACHE_DIR)
                    with open(os.path.join(CACHE_DIR, "geo.json"), "w", encoding="utf-8") as f:
                        json.dump(self.geo, f)
                except OSError:
                    pass
                self.weather_for(city, callback)
            reply.finished.connect(geo_done)
            return
        lat, lon, place = geo
        url = WEATHER_API + "?" + urlencode({
            "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 1,
            "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min"})
        reply = self.nam.get(QNetworkRequest(QUrl(url)))

        def done(r=reply):
            data = bytes(r.readAll())
            r.deleteLater()
            try:
                js = json.loads(data.decode("utf-8"))
                cur = js["current"]
                daily = js.get("daily") or {}
                code = int(cur.get("weather_code", 0))
                icon, text = WEATHER_CODES.get(code, ("🌡️", "Wetter"))

                def first(key):
                    vals = daily.get(key) or []
                    return float(vals[0]) if vals and vals[0] is not None else None
                callback({"temp": float(cur["temperature_2m"]), "icon": icon, "text": text,
                          "place": place, "feels": cur.get("apparent_temperature"),
                          "wind": cur.get("wind_speed_10m"), "max": first("temperature_2m_max"),
                          "min": first("temperature_2m_min")})
            except (ValueError, KeyError, TypeError):
                callback(None)
        reply.finished.connect(done)

    def ping(self, host, port, callback):
        """Antwortzeit per TCP-Verbindung messen (ohne root, ohne ping-Programm)."""
        sock = QTcpSocket(self)
        start = time.time()
        state = {"done": False}

        def finish(ok):
            if state["done"]:
                return
            state["done"] = True
            sock.abort()
            sock.deleteLater()
            callback(int((time.time() - start) * 1000) if ok else None)
        sock.connected.connect(lambda: finish(True))
        err = getattr(sock, "errorOccurred", None)
        if err is not None:
            err.connect(lambda _e: finish(False))
        sock.connectToHost(host, port)
        QTimer.singleShot(3000, lambda: finish(False))

    def refresh_weather(self, btn, announce=False):
        bid = btn["id"]
        city = (btn.get("target") or "").strip() or "Rostock"
        self.weather_time[bid] = time.time()
        geo = self.geo.get(city.lower())
        if geo is None:
            url = WEATHER_GEO + "?" + urlencode({"name": city, "count": 1, "language": "de",
                                                  "format": "json"})
            reply = self.nam.get(QNetworkRequest(QUrl(url)))

            def geo_done(r=reply):
                data = bytes(r.readAll())
                r.deleteLater()
                try:
                    res = json.loads(data.decode("utf-8")).get("results") or []
                    first = res[0]
                    self.geo[city.lower()] = [float(first["latitude"]), float(first["longitude"]),
                                              str(first.get("name", city))]
                except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                    self.set(bid, "–", f"Ort „{city}“ nicht gefunden", icon="🌐")
                    return
                try:
                    private_dir(CACHE_DIR)
                    with open(os.path.join(CACHE_DIR, "geo.json"), "w", encoding="utf-8") as f:
                        json.dump(self.geo, f)
                except OSError:
                    pass
                self.refresh_weather(btn, announce)
            reply.finished.connect(geo_done)
            return
        lat, lon, place = geo
        url = WEATHER_API + "?" + urlencode({
            "latitude": lat, "longitude": lon, "timezone": "auto",
            "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m"})
        reply = self.nam.get(QNetworkRequest(QUrl(url)))

        def done(r=reply):
            data = bytes(r.readAll())
            r.deleteLater()
            try:
                cur = json.loads(data.decode("utf-8"))["current"]
                temp = float(cur["temperature_2m"])
                code = int(cur.get("weather_code", 0))
            except (ValueError, KeyError, TypeError):
                self.set(bid, "–", "Wetter nicht erreichbar", icon="🌐")
                return
            icon, text = WEATHER_CODES.get(code, ("🌡️", "Wetter"))
            self.set(bid, f"{temp:.0f}°", f"{text} · {place}", icon=icon)
            if announce:
                feels = cur.get("apparent_temperature")
                wind = cur.get("wind_speed_10m")
                extra = []
                if feels is not None:
                    extra.append(f"gefühlt {float(feels):.0f}°")
                if wind is not None:
                    extra.append(f"Wind {float(wind):.0f} km/h")
                self.win.toast(f"{icon} {place}: {temp:.0f}°, {text}" +
                               (" · " + " · ".join(extra) if extra else ""))
        reply.finished.connect(done)

    # -- EarnWatch -----------------------------------------------------------

    def refresh_earnwatch(self, btn, announce=False):
        """Holt die zusammengefassten Zahlen über die Nur-Lese-Schnittstelle /api/widget."""
        bid = btn["id"]
        key = "earn:" + bid
        parsed = parse_earnwatch_target(btn.get("target"))
        if not parsed:
            self.set(bid, btn.get("name", "EarnWatch"), "Ziel: Adresse Schlüssel", alert=True)
            return
        if key in self._busy:
            return
        self._busy.add(key)
        self.earn_time[bid] = time.time()
        base, token = parsed
        req = QNetworkRequest(QUrl(base + "/api/widget"))
        req.setRawHeader(b"Authorization", b"Bearer " + token.encode())
        req.setRawHeader(b"Accept", b"application/json")
        reply = self.nam.get(req)
        host = QUrl(base).host()
        # EarnWatch nutzt im Heimnetz ein eigenes Zertifikat (Caddy „tls internal“)
        reply.sslErrors.connect(lambda _e, r=reply: is_local_host(host) and r.ignoreSslErrors())
        state = {"done": False}

        def done(r=reply):
            if state["done"]:
                return
            state["done"] = True
            self._busy.discard(key)
            status = r.attribute(HTTP_STATUS_ATTR)
            data = bytes(r.readAll())
            r.deleteLater()
            name = btn.get("name", "EarnWatch")
            if status == 401:
                self.set(bid, name, "Schlüssel ungültig – neu eintragen", alert=True)
                return
            if status == 429:
                self.set(bid, name, "zu viele Versuche – kurz warten", alert=True)
                return
            try:
                d = json.loads(data.decode("utf-8"))
                today = str(d["today_fmt"])
            except (ValueError, KeyError, TypeError, AttributeError):
                old = self.earn.get(bid)
                if old:
                    self.set(bid, old["today_fmt"], "⚠ EarnWatch nicht erreichbar", alert=True)
                else:
                    self.set(bid, name, "✗ EarnWatch nicht erreichbar", alert=True)
                return
            self.earn[bid] = d
            parts = [f"Woche {d.get('week_fmt', '–')}", f"Monat {d.get('month_fmt', '–')}"]
            if d.get("devices_total"):
                parts.append(f"🖥 {d.get('devices_online', 0)}/{d['devices_total']}")
            errors, updated = safe_int(d.get("errors")), safe_int(d.get("updated"))
            stale = updated and time.time() - updated > 3 * 3600
            if errors:
                parts.append(f"⚠ {errors} Fehler")
            elif stale:
                parts.append("⚠ Daten alt")
            self.set(bid, f"{today} heute", " · ".join(parts), alert=bool(errors or stale))
            if announce:
                self.win.toast(self.earnwatch_text(bid))

        reply.finished.connect(done)
        QTimer.singleShot(8000, lambda r=reply: (not state["done"]) and r.abort())

    def earnwatch_text(self, bid):
        d = self.earn.get(bid)
        if not d:
            return "📈 EarnWatch: noch keine Daten"
        text = (f"📈 Heute {d.get('today_fmt')} · Woche {d.get('week_fmt')} · Monat {d.get('month_fmt')}"
                f" · Guthaben {d.get('balance_fmt')}")
        top = d.get("top") or []
        if top:
            text += " · " + ", ".join(f"{t.get('name')} {t.get('today_fmt')}" for t in top[:3])
        if d.get("streak"):
            text += f" · 🔥 {d['streak']} Tage"
        return text

    # -- Timer ---------------------------------------------------------------

    def _minutes(self, btn):
        try:
            return max(0.1, min(1440.0, float(str(btn.get("target", "25")).replace(",", "."))))
        except ValueError:
            return 25.0

    def toggle_timer(self, btn):
        bid = btn["id"]
        st = self.timers.get(bid)
        if st and st.get("end") and st["end"] > time.time():
            self.timers[bid] = {"end": None, "done": False}       # anhalten
            self.win.toast("⏱ Timer gestoppt")
        else:
            self.timers[bid] = {"end": time.time() + self._minutes(btn) * 60, "done": False}
            self.win.toast(f"⏱ Timer läuft: {btn.get('name', '')}")
        self._show_timer(btn, time.time())

    def _show_timer(self, btn, now):
        bid = btn["id"]
        st = self.timers.get(bid) or {}
        total = self._minutes(btn) * 60
        if st.get("end"):
            left = st["end"] - now
            if left <= 0:
                if not st.get("done"):
                    st["done"] = True
                    QApplication.beep()
                    self.win.toast(f"⏰ {btn.get('name', 'Timer')}: Zeit ist um!")
                self.set(bid, "00:00", "⏰ Zeit ist um! Tippen = neu starten", alert=True)
                return
            m, s = divmod(int(left + 0.999), 60)
            self.set(bid, f"{m:02d}:{s:02d}", f"{btn.get('name', '')} · tippen = stoppen", alert=False)
        else:
            m, s = divmod(int(total), 60)
            self.set(bid, f"{m:02d}:{s:02d}", f"{btn.get('name', '')} · tippen = starten", alert=False)

    # -- Drucker -------------------------------------------------------------

    def _printer_update(self, bid):
        printer = self.printers.get(bid)
        btn = next((b for b in self.buttons("printer") if b.get("id") == bid), None)
        if printer is None or btn is None:
            return
        info = printer.summary()
        state = info["state"]
        if not info["online"] and not state:
            self.set(bid, btn.get("name", ""), info["error"] or "offline", alert=False)
        elif state in ("RUNNING", "PAUSE", "PREPARE") and info["percent"] is not None:
            sub = []
            if info["remaining"] is not None:
                sub.append(f"noch {_fmt_duration(info['remaining'] * 60)}")
            if info["nozzle"] is not None:
                sub.append(f"🔥 {info['nozzle']:.0f}°/{info['bed'] or 0:.0f}°")
            label = f"{info['percent']:.0f} %" + (" ⏸" if state == "PAUSE" else "")
            self.set(bid, label, " · ".join(sub), alert=False)
        else:
            sub = info["file"] if state in ("FINISH", "FAILED") and info["file"] else btn.get("name", "")
            self.set(bid, info["state_text"] + (" ✓" if state == "FINISH" else ""), sub,
                     alert=info["problem"])
        self.printer_changed.emit(bid)


class DockerPage(QWidget):
    """Alle Container mit Status – starten, stoppen, neu starten."""
    home_requested = pyqtSignal()

    def __init__(self, hub, parent=None):
        super().__init__(parent)
        self.hub = hub
        self.target = ""
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        bar, h, back, self.title = page_bar("🐳 Docker")
        back.clicked.connect(self.home_requested.emit)
        reload_ = touch_button("↻", 40)
        reload_.setFixedWidth(52)
        reload_.clicked.connect(self.refresh)
        h.addWidget(reload_)
        v.addWidget(bar)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(NO_FRAME)
        self.area.setHorizontalScrollBarPolicy(SCROLLBAR_OFF)
        self.inner = QWidget()
        self.list = QVBoxLayout(self.inner)
        self.list.setContentsMargins(8, 4, 8, 8)
        self.list.setSpacing(6)
        self.list.addStretch(1)
        self.area.setWidget(self.inner)
        QScroller.grabGesture(self.area.viewport(), SCROLL_GESTURE)
        v.addWidget(self.area, 1)

    def open(self, btn):
        self.target = btn.get("target", "") or ""
        where = self.target.replace("ssh://", "") if self.target else "dieser Pi"
        self.title.setText(f"🐳 Docker – {where}")
        self._show(self.hub.docker.get(self.target))
        self.refresh()

    def refresh(self):
        self.hub.refresh_docker(self.target, callback=self._show)

    def _clear(self):
        while self.list.count() > 1:
            item = self.list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _show(self, info):
        self._clear()
        if info is None:
            self.list.insertWidget(0, plain_label("Wird geladen …", "color: #94a3b8; padding: 10px;"))
            return
        if not info.get("ok"):
            msg = info.get("error") or "Docker ist nicht erreichbar."
            if "permission denied" in msg.lower():
                msg = ("Keine Berechtigung für Docker. Einmal im Terminal "
                       "„sudo usermod -aG docker $USER“ eingeben und neu anmelden.")
            lbl = plain_label(msg, "color: #fca5a5; padding: 10px; font-size: 15px;")
            lbl.setWordWrap(True)
            self.list.insertWidget(0, lbl)
            return
        conts = sorted(info.get("containers", []), key=lambda c: (c.get("State") != "running",
                                                                   str(c.get("Names", "")).lower()))
        if not conts:
            self.list.insertWidget(0, plain_label("Keine Container gefunden.", "color: #94a3b8;"))
        for i, c in enumerate(conts):
            self.list.insertWidget(i, self._row(c))

    def _row(self, c):
        name = str(c.get("Names", "?"))
        state = str(c.get("State", "")).lower()
        status = str(c.get("Status", ""))
        color = {"running": "#22c55e", "restarting": "#f59e0b", "paused": "#f59e0b"}.get(state, "#ef4444")
        if "unhealthy" in status.lower():
            color = "#f59e0b"
        row = QFrame()
        row.setObjectName("crow")
        row.setStyleSheet("#crow { background: #1e293b; border-radius: 12px; }")
        h = QHBoxLayout(row)
        h.setContentsMargins(12, 6, 6, 6)
        dot = plain_label("●", f"font-size: 22px; color: {color};")
        h.addWidget(dot)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addWidget(plain_label(name, "font-size: 17px; font-weight: 600;"))
        texts.addWidget(plain_label(f"{status} · {c.get('Image', '')}"[:70], "font-size: 13px; color: #94a3b8;"))
        h.addLayout(texts, 1)
        actions = [("▶", "start")] if state != "running" else [("↻", "restart"), ("⏹", "stop")]
        for text, action in actions:
            b = touch_button(text, 44, "font-size: 20px; padding: 0; background: #334155;")
            b.setFixedWidth(54)
            b.clicked.connect(lambda _=False, a=action, n=name: self._action(a, n))
            h.addWidget(b)
        return row

    def _action(self, action, name):
        def run():
            proc = QProcess(self)
            proc.setProcessEnvironment(self.hub.docker_env(self.target))
            proc.setProcessChannelMode(MERGED_CHANNELS)

            def finished(*_a):
                ok = proc.exitStatus() == NORMAL_EXIT and proc.exitCode() == 0
                out = bytes(proc.readAll()).decode("utf-8", errors="replace").strip().splitlines()
                proc.deleteLater()
                words = {"start": "gestartet", "stop": "gestoppt", "restart": "neu gestartet"}
                self.window().toast(f"✓ {name} {words[action]}" if ok else
                                    f"✗ {name}: {out[-1][:80] if out else 'Fehler'}")
                self.refresh()
            proc.finished.connect(finished)
            proc.start("docker", [action, name])
            self.window().toast(f"{name} …")
        if action == "stop":
            self.window().overlay.ask(f"Container „{name}“ stoppen?", "Stoppen", run, danger=True)
        else:
            run()


class TailscalePage(QWidget):
    """Tailscale: Zustand, Geräte im Tailnet, Verbinden/Trennen, Exit-Node, Anmelden."""
    home_requested = pyqtSignal()

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.svc = service
        self._sig = None
        self._login_url = ""
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        bar, h, back, self.title = page_bar("🔗 Tailscale")
        back.clicked.connect(self.home_requested.emit)
        reload_ = touch_button("↻", 40)
        reload_.setFixedWidth(52)
        reload_.clicked.connect(self.svc.refresh)
        h.addWidget(reload_)
        v.addWidget(bar)

        # Zustand dieses Pi
        card = QFrame()
        card.setObjectName("tscard")
        card.setStyleSheet("#tscard { background: #1e293b; border-radius: 14px; }")
        ch = QHBoxLayout(card)
        ch.setContentsMargins(14, 8, 10, 8)
        ch.setSpacing(12)
        self.dot = plain_label("●", "font-size: 30px; color: #64748b;")
        ch.addWidget(self.dot)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        self.state_lbl = plain_label("…", "font-size: 20px; font-weight: 700;")
        self.me_lbl = plain_label("", "font-size: 14px; color: #cbd5e1;")
        self.net_lbl = plain_label("", "font-size: 13px; color: #94a3b8;")
        for lbl in (self.state_lbl, self.me_lbl, self.net_lbl):
            lbl.setWordWrap(True)
            texts.addWidget(lbl)
        ch.addLayout(texts, 1)
        self.exit_off_btn = touch_button("Exit-Node aus", 44, "background: #334155; padding: 0 12px;")
        self.exit_off_btn.clicked.connect(self._exit_off)
        self.toggle_btn = touch_button("", 44)
        self.toggle_btn.setMinimumWidth(130)
        self.toggle_btn.clicked.connect(self._toggle)
        ch.addWidget(self.exit_off_btn)
        ch.addWidget(self.toggle_btn)
        wrap = QHBoxLayout()
        wrap.setContentsMargins(8, 0, 8, 0)
        wrap.addWidget(card)
        v.addLayout(wrap)

        # Anmelden mit QR-Code
        self.login_box = QFrame()
        self.login_box.setObjectName("tslogin")
        self.login_box.setStyleSheet("#tslogin { background: #0f172a; border: 1px solid #334155;"
                                     " border-radius: 14px; }")
        lh = QHBoxLayout(self.login_box)
        lh.setContentsMargins(12, 10, 12, 10)
        lh.setSpacing(14)
        self.qr = QLabel()
        self.qr.setFixedSize(176, 176)
        self.qr.setAlignment(ALIGN_CENTER)
        self.qr.setWordWrap(True)
        self.qr.setStyleSheet("background: white; color: #0f172a; border-radius: 10px; font-size: 13px;")
        lh.addWidget(self.qr)
        lt = QVBoxLayout()
        lt.setSpacing(6)
        lt.addWidget(plain_label("Bei Tailscale anmelden", "font-size: 18px; font-weight: 700;"))
        info = plain_label("Scanne den Code mit dem Handy und melde dich dort an. "
                           "Oder öffne die Adresse am PC:", "font-size: 14px; color: #cbd5e1;")
        info.setWordWrap(True)
        lt.addWidget(info)
        self.url_lbl = plain_label("", "font-size: 14px; color: #93c5fd;")
        self.url_lbl.setWordWrap(True)
        lt.addWidget(self.url_lbl)
        lt.addStretch(1)
        row = QHBoxLayout()
        cancel = touch_button("Abbrechen", 40, "background: #334155; padding: 0 14px;")
        cancel.clicked.connect(self.svc.cancel_login)
        row.addWidget(cancel)
        row.addStretch(1)
        lt.addLayout(row)
        lh.addLayout(lt, 1)
        self.login_box.hide()
        lw = QHBoxLayout()
        lw.setContentsMargins(8, 0, 8, 0)
        lw.addWidget(self.login_box)
        v.addLayout(lw)

        # Geräte im Tailnet
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(NO_FRAME)
        self.area.setHorizontalScrollBarPolicy(SCROLLBAR_OFF)
        self.inner = QWidget()
        self.list = QVBoxLayout(self.inner)
        self.list.setContentsMargins(8, 2, 8, 8)
        self.list.setSpacing(6)
        self.list.addStretch(1)
        self.area.setWidget(self.inner)
        QScroller.grabGesture(self.area.viewport(), SCROLL_GESTURE)
        v.addWidget(self.area, 1)

        self.svc.changed.connect(self._show)
        self.svc.login_url.connect(self._show_login)

    def open(self):
        self._sig = None
        self._show(self.svc.status)
        self.svc.refresh()

    # -- Anzeige -----------------------------------------------------------

    def _show(self, st):
        installed, ok, state = st.get("installed"), st.get("ok"), st.get("state", "")
        peers = st.get("peers", []) if ok else []
        online = sum(1 for p in peers if p["online"])
        if ok and state == "Running":
            self.title.setText(f"🔗 Tailscale – {online} von {len(peers)} Geräten online")
        else:
            self.title.setText("🔗 Tailscale")
        color = TAILSCALE_COLORS.get(state, "#64748b") if ok else ("#64748b" if not installed else "#ef4444")
        self.dot.setStyleSheet(f"font-size: 30px; color: {color};")
        if not installed:
            self.state_lbl.setText("Nicht installiert")
            self.me_lbl.setText("Tailscale ist auf diesem Pi noch nicht installiert.")
            self.net_lbl.setText("Im Terminal im TouchDeck-Ordner:  bash install.sh --tailscale")
        elif not st.get("time"):
            self.state_lbl.setText("Wird geladen …")
            self.me_lbl.setText("")
            self.net_lbl.setText("")
        elif not ok:
            err = st.get("error") or "Keine Verbindung zu Tailscale"
            self.state_lbl.setText(err)
            self.me_lbl.setText("Im Terminal:  sudo systemctl enable --now tailscaled"
                                if "läuft nicht" in err else "")
            self.net_lbl.setText("")
        else:
            me = st.get("self") or {}
            self.state_lbl.setText(TAILSCALE_STATES.get(state, state or "…"))
            self.me_lbl.setText(" · ".join(x for x in (me.get("name"), me.get("ip"), st.get("tailnet")) if x))
            if state == "Running":
                self.net_lbl.setText(f"Internet: über {st['exit_node']} (Exit-Node)" if st.get("exit_node")
                                     else "Internet: direkt, kein Exit-Node")
            elif state == "Stopped":
                self.net_lbl.setText("Der Pi ist gerade nicht in deinem Tailnet.")
            elif state == "NeedsLogin":
                self.net_lbl.setText("Tippe auf „Anmelden“ und scanne den QR-Code mit dem Handy.")
            elif state == "NeedsMachineAuth":
                self.net_lbl.setText("Gib den Pi in der Tailscale-Verwaltung (login.tailscale.com) frei.")
            else:
                self.net_lbl.setText("")
        show_toggle = bool(installed and ok and state in ("Running", "Stopped", "NeedsLogin"))
        self.toggle_btn.setVisible(show_toggle)
        if state == "Running":
            text, bg = "Trennen", "#7f1d1d"
        elif state == "NeedsLogin":
            text, bg = "Anmelden", "#2563eb"
        else:
            text, bg = "Verbinden", "#15803d"
        self.toggle_btn.setText(text)
        self.toggle_btn.setStyleSheet(f"background: {bg}; font-weight: 600; padding: 0 14px;")
        self.exit_off_btn.setVisible(bool(ok and state == "Running" and st.get("exit_node")))
        if state == "NeedsLogin" and st.get("auth_url") and not self._login_url:
            self._show_login(st["auth_url"])
        elif state == "Running" and self._login_url:
            self._show_login("")
        self._rows(st, peers)

    def _rows(self, st, peers):
        sig = json.dumps([st.get("state"), st.get("ok")] +
                         [(p["name"], p["ip"], p["os"], p["online"], p["exit_node"], p["exit_option"],
                           _ago(p["last_seen"])) for p in peers])
        if sig == self._sig:
            return          # nichts geändert: Liste nicht neu bauen (sonst flackert sie beim Tippen)
        self._sig = sig
        while self.list.count() > 1:
            item = self.list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not peers:
            if st.get("ok") and st.get("state") == "Running":
                self.list.insertWidget(0, plain_label("Noch keine anderen Geräte in deinem Tailnet.",
                                                      "color: #94a3b8; padding: 10px;"))
            return
        for i, p in enumerate(peers):
            self.list.insertWidget(i, self._row(p))

    def _row(self, p):
        row = QFrame()
        row.setObjectName("tsrow")
        row.setStyleSheet("#tsrow { background: #1e293b; border-radius: 12px; }")
        h = QHBoxLayout(row)
        h.setContentsMargins(12, 6, 6, 6)
        h.setSpacing(8)
        h.addWidget(plain_label("●", f"font-size: 20px; color: {'#22c55e' if p['online'] else '#475569'};"))
        icon, os_name = TAILSCALE_OS.get(p["os"].lower(), ("🖥️", p["os"] or "Gerät"))
        h.addWidget(plain_label(icon, "font-size: 22px;"))
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addWidget(plain_label(p["name"], "font-size: 17px; font-weight: 600;"))
        if p["online"]:
            how = "online" + (" · Exit-Node aktiv" if p["exit_node"] else "")
        else:
            seen = _ago(p["last_seen"])
            how = "offline" + (f" · zuletzt online {seen}" if seen else "")
        texts.addWidget(plain_label(" · ".join(x for x in (os_name, p["ip"], how) if x),
                                    "font-size: 13px; color: #94a3b8;"))
        h.addLayout(texts, 1)
        ping = touch_button("Ping", 44, "background: #334155; padding: 0 10px;")
        ping.setFixedWidth(70)
        ping.clicked.connect(lambda _=False, n=p: self._ping(n))
        h.addWidget(ping)
        if p["exit_option"]:
            active = p["exit_node"]
            ex = touch_button("✓ Exit-Node" if active else "Exit-Node", 44,
                              f"QPushButton {{ background: {'#15803d' if active else '#334155'}; padding: 0 10px; }}"
                              "QPushButton:disabled { background: #1f2937; color: #64748b; }")
            ex.setFixedWidth(112)
            ex.setEnabled(p["online"] or active)
            ex.clicked.connect(lambda _=False, n=p: self._exit(n))
            h.addWidget(ex)
        return row

    def _show_login(self, url):
        self._login_url = url
        if not url:
            self.login_box.hide()
            return
        self.url_lbl.setText(url.replace("/", "/\u200b"))
        self.qr.setPixmap(QPixmap())
        self.qr.setText("QR-Code wird erstellt …")
        qr_pixmap(url, 160, self, lambda pm, u=url: self._set_qr(u, pm))
        self.login_box.show()

    def _set_qr(self, url, pm):
        if url != self._login_url:
            return
        if pm is None:
            self.qr.setText("Kein QR-Code möglich (Programm „qrencode“ fehlt) – die Adresse rechts geht auch.")
        else:
            self.qr.setPixmap(pm)

    # -- Aktionen ----------------------------------------------------------

    def _toggle(self):
        win = self.window()
        state = self.svc.status.get("state")
        if state == "Running":
            win.require_unlock(lambda: win.overlay.ask(
                "Tailscale trennen? Der Pi ist dann nicht mehr über Tailscale erreichbar.",
                "Trennen", self.svc.bring_down, danger=True))
        elif state == "NeedsLogin":
            win.require_unlock(self.svc.login)
        else:
            win.require_unlock(self.svc.bring_up)

    def _exit(self, node):
        win = self.window()
        if node.get("exit_node"):
            self._exit_off()
            return
        win.require_unlock(lambda: win.overlay.ask(
            f"Das ganze Internet des Pi über „{node['name']}“ leiten? Das Heimnetz bleibt erreichbar.",
            "Ja, Exit-Node", lambda: self.svc.set_exit_node(node)))

    def _exit_off(self):
        self.window().require_unlock(lambda: self.svc.set_exit_node(None))

    def _ping(self, node):
        win = self.window()
        win.toast(f"Ping an {node['name']} …")
        self.svc.ping(node, lambda text, n=node["name"]: win.toast(f"📶 {n}: {text}"))


class PrinterPage(QWidget):
    """Bambu-Lab-Drucker: Fortschritt, Temperaturen, Steuerung."""
    home_requested = pyqtSignal()

    def __init__(self, hub, parent=None):
        super().__init__(parent)
        self.hub = hub
        self.bid = None
        self.light_on = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        bar, _h, back, self.title = page_bar("🖨️ Drucker")
        back.clicked.connect(self.home_requested.emit)
        v.addWidget(bar)

        body = QVBoxLayout()
        body.setContentsMargins(16, 6, 16, 8)
        body.setSpacing(8)
        top = QHBoxLayout()
        self.percent = plain_label("–", "font-size: 56px; font-weight: 800; color: white;")
        top.addWidget(self.percent)
        texts = QVBoxLayout()
        self.state_lbl = plain_label("", "font-size: 22px; font-weight: 700;")
        self.file_lbl = plain_label("", "font-size: 15px; color: #cbd5e1;")
        self.file_lbl.setWordWrap(True)
        texts.addWidget(self.state_lbl)
        texts.addWidget(self.file_lbl)
        top.addLayout(texts, 1)
        body.addLayout(top)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(14)
        self.bar.setRange(0, 100)
        self.bar.setStyleSheet("QProgressBar { background: #334155; border: none; border-radius: 7px; }"
                               "QProgressBar::chunk { background: #22c55e; border-radius: 7px; }")
        body.addWidget(self.bar)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        self.cells = {}
        for i, (key, label) in enumerate([("time", "⏳ Restzeit"), ("eta", "🏁 Fertig um"),
                                          ("layer", "🧱 Schicht"), ("nozzle", "🔥 Düse"),
                                          ("bed", "🛏 Bett"), ("conn", "📶 Verbindung")]):
            box = QFrame()
            box.setObjectName("cell")
            box.setStyleSheet("#cell { background: #1e293b; border-radius: 12px; }")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(10, 6, 10, 6)
            bl.addWidget(plain_label(label, "font-size: 13px; color: #94a3b8;"))
            val = plain_label("–", "font-size: 19px; font-weight: 700;")
            bl.addWidget(val)
            self.cells[key] = val
            grid.addWidget(box, i // 3, i % 3)
        body.addLayout(grid)
        ctrl = QHBoxLayout()
        self.pause_btn = touch_button("⏸ Pause", 48)
        self.pause_btn.clicked.connect(self._pause_resume)
        stop = touch_button("⏹ Abbrechen", 48, "background: #7f1d1d;")
        stop.clicked.connect(self._stop)
        self.light_btn = touch_button("💡 Licht", 48)
        self.light_btn.clicked.connect(self._light)
        for b in (self.pause_btn, stop, self.light_btn):
            ctrl.addWidget(b, 1)
        body.addLayout(ctrl)
        hint = plain_label("Anzeigen klappt immer. Steuern nur, wenn am Drucker „LAN-only“ und "
                           "„Entwicklermodus“ eingeschaltet sind.", "font-size: 12px; color: #64748b;")
        hint.setWordWrap(True)
        body.addWidget(hint)
        body.addStretch(1)
        v.addLayout(body, 1)
        self.hub.printer_changed.connect(self._changed)

    def open(self, btn):
        self.bid = btn["id"]
        self.title.setText(f"🖨️ {btn.get('name', 'Drucker')}")
        printer = self.hub.printers.get(self.bid)
        if printer is not None:
            printer.request_full()
        self._changed(self.bid)

    def _printer(self):
        return self.hub.printers.get(self.bid)

    def _changed(self, bid):
        if bid != self.bid:
            return
        printer = self._printer()
        if printer is None:
            self.state_lbl.setText("Nicht eingerichtet")
            self.file_lbl.setText("Im Editor als Ziel eintragen: IP Seriennummer Zugangscode")
            return
        info = printer.summary()
        pct = info["percent"]
        self.percent.setText(f"{pct:.0f} %" if pct is not None else "–")
        self.bar.setValue(int(pct or 0))
        self.state_lbl.setText(info["state_text"])
        self.file_lbl.setText(info["file"])
        rem = info["remaining"]
        active = info["state"] in ("RUNNING", "PAUSE", "PREPARE")
        self.cells["time"].setText(_fmt_duration(rem * 60) if rem is not None and active else "–")
        self.cells["eta"].setText(datetime.fromtimestamp(time.time() + rem * 60).strftime("%H:%M")
                                  if rem is not None and active else "–")
        lay, lays = info["layer"], info["layers"]
        self.cells["layer"].setText(f"{lay} / {lays}" if lay is not None and lays else "–")

        def temp(cur, target):
            if cur is None:
                return "–"
            return f"{cur:.0f}°" + (f" → {target:.0f}°" if target else "")
        self.cells["nozzle"].setText(temp(info["nozzle"], info["nozzle_target"]))
        self.cells["bed"].setText(temp(info["bed"], info["bed_target"]))
        self.cells["conn"].setText("verbunden" if info["online"] else (info["error"] or "offline")[:24])
        self.pause_btn.setText("▶ Weiter" if info["state"] == "PAUSE" else "⏸ Pause")

    def _pause_resume(self):
        printer = self._printer()
        if printer is None:
            return
        printer.command("resume" if printer.summary()["state"] == "PAUSE" else "pause")
        self.window().toast("Befehl gesendet")

    def _stop(self):
        printer = self._printer()
        if printer is None:
            return
        self.window().overlay.ask("Druck wirklich abbrechen?", "Abbrechen",
                                  lambda: (printer.command("stop"), self.window().toast("Befehl gesendet")),
                                  danger=True)

    def _light(self):
        printer = self._printer()
        if printer is None:
            return
        self.light_on = not self.light_on
        printer.light(self.light_on)
        self.window().toast("💡 Licht an" if self.light_on else "💡 Licht aus")


class SystemVolume(QObject):
    """Lautstärke des Pi über PipeWire (wpctl) oder PulseAudio (pactl)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tool = "wpctl" if shutil.which("wpctl") else ("pactl" if shutil.which("pactl") else None)

    def get(self, callback):
        if self.tool is None:
            return
        proc = QProcess(self)

        def done(*_a, p=proc):
            try:
                out = bytes(p.readAllStandardOutput()).decode(errors="replace")
                p.deleteLater()
            except RuntimeError:
                return
            if self.tool == "wpctl":
                m = re.search(r"Volume:\s*([0-9.]+)", out)
                if m:
                    callback(int(round(float(m.group(1)) * 100)))
            else:
                m = re.search(r"(\d+)%", out)
                if m:
                    callback(int(m.group(1)))
        proc.finished.connect(done)
        if self.tool == "wpctl":
            proc.start("wpctl", ["get-volume", "@DEFAULT_AUDIO_SINK@"])
        else:
            proc.start("pactl", ["get-sink-volume", "@DEFAULT_SINK@"])

    def set(self, percent):
        percent = max(0, min(100, int(percent)))
        if self.tool == "wpctl":
            QProcess.startDetached("wpctl", ["set-volume", "@DEFAULT_AUDIO_SINK@", f"{percent / 100:.2f}"])
        elif self.tool == "pactl":
            QProcess.startDetached("pactl", ["set-sink-volume", "@DEFAULT_SINK@", f"{percent}%"])


class TextPrompt(QWidget):
    """Kleines Eingabefenster mit Bildschirmtastatur (z. B. für den Wetter-Ort)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("prompt")
        self.setAttribute(WA_STYLED_BG, True)
        self.setStyleSheet("#prompt { background: rgba(0,0,0,215); } #promptbox { background: #1e293b;"
                           " border-radius: 16px; }")
        self._callback = None
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 8)
        box = QFrame()
        box.setObjectName("promptbox")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 10, 14, 10)
        self.title = plain_label("", "font-size: 18px; font-weight: 700;")
        row = QHBoxLayout()
        self.edit = QLineEdit()
        self.edit.setFixedHeight(42)
        cancel = touch_button("Abbrechen", 42)
        ok = touch_button("OK", 42, "background: #15803d; font-weight: 700;")
        ok.setFixedWidth(90)
        cancel.clicked.connect(self.hide)
        ok.clicked.connect(self._ok)
        row.addWidget(self.edit, 1)
        row.addWidget(cancel)
        row.addWidget(ok)
        bl.addWidget(self.title)
        bl.addLayout(row)
        v.addWidget(box)
        self.kb = Keyboard()
        self.kb.target = self.edit
        self.kb.enter.connect(self._ok)
        v.addWidget(self.kb, 1)
        self.hide()

    def ask(self, title, text, callback):
        self._callback = callback
        self.title.setText(title)
        self.edit.setText(text)
        self.edit.selectAll()
        self.kb.reset()
        if self.parentWidget():
            self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.edit.setFocus()

    def _ok(self):
        self.hide()
        cb, self._callback = self._callback, None
        if cb:
            cb(self.edit.text())


class PinPad(QWidget):
    """Zahlenfeld für die PIN, liegt über dem ganzen Fenster."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("pinpad")
        self.setAttribute(WA_STYLED_BG, True)
        self.setStyleSheet(
            "#pinpad { background: rgba(0, 0, 0, 200); }"
            "#pinbox { background: #1e293b; border-radius: 18px; }"
            "#pinbox QPushButton { background: #334155; font-size: 24px; border-radius: 12px; }"
            "#pinbox QPushButton:pressed { background: #64748b; }"
        )
        self._callback = None
        self._allow_empty = False
        self.entry = ""

        box = QFrame()
        box.setObjectName("pinbox")
        box.setFixedWidth(300)
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(6)
        self.title = plain_label("", "font-size: 17px; font-weight: 600;")
        self.title.setWordWrap(True)
        self.title.setAlignment(ALIGN_CENTER)
        self.dots = plain_label("", "font-size: 26px; letter-spacing: 6px;")
        self.dots.setAlignment(ALIGN_CENTER)
        self.dots.setFixedHeight(34)
        self.msg = plain_label("", "font-size: 14px; color: #f87171;")
        self.msg.setAlignment(ALIGN_CENTER)
        v.addWidget(self.title)
        v.addWidget(self.dots)
        v.addWidget(self.msg)
        grid = QGridLayout()
        grid.setSpacing(6)
        keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "⌫", "0", "✓"]
        for i, key in enumerate(keys):
            btn = QPushButton(key)
            btn.setFocusPolicy(NO_FOCUS)
            btn.setFixedHeight(48)
            if key == "✓":
                btn.setStyleSheet("background: #15803d;")
            btn.clicked.connect(lambda _=False, k=key: self._press(k))
            grid.addWidget(btn, i // 3, i % 3)
        v.addLayout(grid)
        cancel = touch_button("Abbrechen", 40)
        cancel.setStyleSheet("background: #0f172a; font-size: 16px;")
        cancel.clicked.connect(self.hide)
        v.addWidget(cancel)

        outer = QVBoxLayout(self)
        outer.addStretch(1)
        mid = QHBoxLayout()
        mid.addStretch(1)
        mid.addWidget(box)
        mid.addStretch(1)
        outer.addLayout(mid)
        outer.addStretch(1)
        self.hide()

    def ask(self, title, callback, allow_empty=False, message=""):
        self._callback = callback
        self._allow_empty = allow_empty
        self.entry = ""
        self.title.setText(title)
        self.msg.setText(message)
        self._update()
        if self.parentWidget():
            self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()

    def _update(self):
        self.dots.setText("●" * len(self.entry) if self.entry else "––––")

    def _press(self, key):
        if key == "⌫":
            self.entry = self.entry[:-1]
        elif key == "✓":
            if len(self.entry) < 4 and not (self._allow_empty and not self.entry):
                self.msg.setText("Mindestens 4 Ziffern")
                return
            self.hide()
            cb, self._callback = self._callback, None
            if cb:
                cb(self.entry)
            return
        elif len(self.entry) < 8:
            self.entry += key
        self.msg.setText("")
        self._update()


# ---------------------------------------------------------------------------
# Hauptfenster
# ---------------------------------------------------------------------------

class SplashOverlay(QWidget):
    """Startanimation: die vier Kacheln des App-Bilds springen herein, ein Fingertipp auf der
    grünen Kachel, dann der Schriftzug – danach blendet alles weich zur Startseite aus.
    Flüssig auch auf dem Pi:
    * Sie läuft erst los, wenn die App fertig aufgebaut ist (vorher steht ein ruhiges Bild).
    * Kacheln und Schrift werden einmal vorgezeichnet und dann nur noch verschoben.
    * Sie ist deckend: die Startseite darunter wird erst zum Ausblenden einmal abgebildet,
      statt bei jedem Bild mitgezeichnet zu werden.
    Ein Tipp überspringt sie."""
    finished = pyqtSignal()
    DURATION = 1.9
    FADE_AT = 1.45

    TILES = (("#2dd4bf", "#0891b2"), ("#a78bfa", "#6366f1"), ("#fbbf24", "#f97316"), ("#a3e635", "#16a34a"))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(WA_OPAQUE_PAINT, True)
        self.t0 = None                # None = ruhiges Startbild, Animation wartet
        self.under_source = None      # liefert ein Bild der Startseite (fürs Ausblenden)
        self._under = None
        self._fresh = False           # Bild der Startseite kurz vor dem Ausblenden erneuert?
        self._skip = False
        self._bg = None
        self._prep = None             # vorgezeichnete Kacheln und Schrift
        self.timer = QTimer(self)
        self.timer.setTimerType(PRECISE_TIMER)
        self.timer.timeout.connect(self._step)
        self.hide()

    def start(self):
        """Sofort zeigen – als ruhiges Bild, bis play() die Animation startet."""
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        QTimer.singleShot(8000, self._failsafe)

    def _failsafe(self):
        """Sicherheitsnetz: nie dauerhaft vor der App stehen bleiben."""
        if not alive(self) or not self.isVisible():
            return
        if self.t0 is None:
            self.play()
        elif not self.timer.isActive():
            self.stop()

    def play(self):
        if self.t0 is not None or not self.isVisible():
            return
        self._prepare()
        self._grab_under()            # das erste Abbilden der Startseite ist teuer – jetzt, solange alles still steht
        self.t0 = time.monotonic()
        if self._skip:
            self.t0 -= self.FADE_AT   # angetippt: gleich weich ausblenden
        self.timer.start(16)
        self.update()

    def _elapsed(self):
        return 0.0 if self.t0 is None else time.monotonic() - self.t0

    def _step(self):
        t = self._elapsed()
        if t >= self.DURATION:
            self.stop()
            return
        if t >= self.FADE_AT - 0.05 and not self._fresh:
            # Kurz vor dem Ausblenden steht alles still: Startseite frisch abbilden (wegen der Uhr).
            # Dauert das länger, wartet die Animation solange – statt danach zu springen.
            started = time.monotonic()
            self._fresh = True
            self._grab_under()
            self.t0 += time.monotonic() - started
        self.update()

    def _grab_under(self):
        """Startseite abbilden – darüber wird ausgeblendet."""
        pm = None
        try:
            if self.under_source is not None:
                pm = self.under_source()
        except Exception:  # noqa: BLE001
            log_error("Startanimation")
            pm = None
        if pm is not None and not pm.isNull():
            self._under = pm
            self.setAttribute(WA_OPAQUE_PAINT, True)
        elif not self._under:
            self._under = False
            self.setAttribute(WA_OPAQUE_PAINT, False)     # dann wie früher: die Seite scheint durch

    def stop(self):
        self.timer.stop()
        self.hide()
        self._bg = self._prep = self._under = None
        self.finished.emit()
        self.deleteLater()

    def mousePressEvent(self, event):
        event.accept()
        if self.t0 is None:
            self._skip = True                                   # noch im Startbild: gleich kurz ausblenden
        else:
            self.t0 = min(self.t0, time.monotonic() - self.FADE_AT)   # sofort weich ausblenden

    def mouseReleaseEvent(self, event):
        event.accept()

    @staticmethod
    def _spring(k):
        """0 → 1 mit leichtem Überschwingen (wie eine Feder)."""
        if k <= 0:
            return 0.0
        if k >= 1:
            return 1.0
        return 1 - math.cos(k * math.pi * 2.2) * math.exp(-5.5 * k)

    def _background(self):
        w, h = self.width(), self.height()
        if self._bg is not None and self._bg.size() == self.size():
            return self._bg
        pm = QPixmap(max(1, w), max(1, h))
        p = QPainter(pm)
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, QColor("#141a33"))
        g.setColorAt(1, QColor("#0a0d1c"))
        p.fillRect(pm.rect(), QBrush(g))
        for cx, cy, col, rad in ((0.2, 0.9, "#14b8a6", 0.7), (0.85, 0.1, "#8b5cf6", 0.65)):
            rg = QRadialGradient(w * cx, h * cy, max(w, h) * rad)
            c = QColor(col)
            c.setAlpha(80)
            rg.setColorAt(0, c)
            c.setAlpha(0)
            rg.setColorAt(1, c)
            p.fillRect(pm.rect(), QBrush(rg))
        p.end()
        self._bg = pm
        return pm

    def _prepare(self):
        """Kacheln (mit Schatten und Glanz) und Schriftzug einmal fertig zeichnen."""
        w, h = self.width(), self.height()
        if self._prep is not None and self._prep["size"] == (w, h):
            return self._prep
        size = min(w, h) * 0.42
        gap = size * 0.08
        tw = (size - gap) / 2
        tr = tw * 0.24
        pad = int(math.ceil(size * 0.04)) + 2
        side = int(math.ceil(tw)) + 2 * pad
        tiles = []
        for c1, c2 in self.TILES:
            pm = QPixmap(side, side)
            pm.fill(TRANSPARENT)
            p = QPainter(pm)
            p.setRenderHint(ANTIALIAS)
            x0 = y0 = pad
            shadow = QPainterPath()
            shadow.addRoundedRect(x0, y0 + size * 0.02, tw, tw, tr, tr)
            p.fillPath(shadow, QColor(0, 0, 0, 90))
            path = QPainterPath()
            path.addRoundedRect(x0, y0, tw, tw, tr, tr)
            g = QLinearGradient(x0, y0, x0 + tw, y0 + tw)
            g.setColorAt(0, QColor(c1))
            g.setColorAt(1, QColor(c2))
            p.fillPath(path, QBrush(g))
            gloss = QLinearGradient(0, y0, 0, y0 + tw / 2)
            gloss.setColorAt(0, QColor(255, 255, 255, 95))
            gloss.setColorAt(1, QColor(255, 255, 255, 0))
            p.setClipPath(path)
            p.fillRect(QRect(int(x0), int(y0), int(tw) + 1, int(tw / 2) + 1), QBrush(gloss))
            p.end()
            tiles.append(pm)
        # Schriftzug mit Versionszeile
        th = int(min(w, h) * 0.11)
        text = QPixmap(max(1, w), max(1, int(th * 1.45)))
        text.fill(TRANSPARENT)
        p = QPainter(text)
        p.setRenderHint(ANTIALIAS)
        f = QFont(self.font())
        f.setPixelSize(int(min(w, h) * 0.085))
        f.setBold(True)
        try:
            f.setLetterSpacing(_enum(QFont, "SpacingType", "PercentageSpacing"), 104)
        except (AttributeError, TypeError):
            pass
        p.setFont(f)
        p.setPen(QColor("white"))
        p.drawText(QRect(0, 0, w, th), ALIGN_CENTER, "TouchDeck")
        f2 = QFont(self.font())
        f2.setPixelSize(int(min(w, h) * 0.032))
        p.setFont(f2)
        p.setPen(QColor(255, 255, 255, 130))
        p.drawText(QRect(0, th, w, int(th * 0.45)), ALIGN_CENTER, f"Version {__version__}")
        p.end()
        self._prep = {"size": (w, h), "tiles": tiles, "pad": pad, "tw": tw, "text": text}
        return self._prep

    def paintEvent(self, _event):
        w, h = self.width(), self.height()
        p = QPainter(self)
        if self.t0 is None:                       # ruhiges Startbild
            p.drawPixmap(0, 0, self._background())
            p.end()
            return
        t = self._elapsed()
        fade_out = max(0.0, min(1.0, (t - self.FADE_AT) / (self.DURATION - self.FADE_AT)))
        under = self._under
        if under and under.size() != self.size():
            under = None
        if fade_out > 0 and under:
            p.drawPixmap(0, 0, under)
        alpha = 1 - fade_out ** 2
        p.setOpacity(alpha)
        p.drawPixmap(0, 0, self._background())
        prep = self._prepare()
        p.setRenderHint(ANTIALIAS)
        p.setRenderHint(SMOOTH_PIXMAP)

        size = min(w, h) * 0.42 * (1 + 0.08 * fade_out)            # beim Ausblenden leicht größer
        grow = size / (min(w, h) * 0.42)
        cx, cy = w / 2, h * 0.44
        gap = size * 0.08
        tw = (size - gap) / 2
        x0, y0 = cx - size / 2, cy - size / 2
        for i, pm in enumerate(prep["tiles"]):
            k = self._spring((t - 0.12 - i * 0.09) / 0.55)
            if k <= 0:
                continue
            tx = x0 + (i % 2) * (tw + gap) + tw / 2
            ty = y0 + (i // 2) * (tw + gap) + tw / 2
            scale = (0.55 + 0.45 * k) * grow                       # bezogen auf das vorgezeichnete Bild
            full = pm.width() * scale
            p.setOpacity(alpha * min(1.0, k * 1.6))
            p.drawPixmap(QRectF(tx - full / 2, ty - full / 2, full, full), pm, QRectF(pm.rect()))
        p.setOpacity(alpha)

        # Fingertipp auf der grünen Kachel: Punkt drückt, Ringe laufen nach außen
        tap = (t - 0.72) / 0.6
        if tap > 0:
            fx = x0 + tw + gap + tw * 0.55
            fy = y0 + tw + gap + tw * 0.55
            dot = self._spring(min(1.0, tap * 1.8))
            p.setPen(QPen(QColor(255, 255, 255, 0)))
            p.setBrush(QColor(255, 255, 255, 240))
            p.drawEllipse(QPointF(fx, fy), tw * 0.12 * dot, tw * 0.12 * dot)
            for j, (rr, a) in enumerate(((0.25, 150), (0.36, 85))):
                k = min(1.0, max(0.0, tap * 1.4 - j * 0.15))
                if k <= 0:
                    continue
                pen = QPen(QColor(255, 255, 255, int(a * (0.4 + 0.6 * k))))
                pen.setWidthF(size * 0.012)
                p.setPen(pen)
                p.setBrush(QBrush())
                p.drawEllipse(QPointF(fx, fy), tw * rr * k, tw * rr * k)
            far = min(1.0, max(0.0, tap - 0.1))
            if 0 < far < 1:
                pen = QPen(QColor(255, 255, 255, int(120 * (1 - far))))
                pen.setWidthF(size * 0.008)
                p.setPen(pen)
                p.drawEllipse(QPointF(fx, fy), tw * (0.4 + 1.4 * far), tw * (0.4 + 1.4 * far))

        # Schriftzug (fertiges Bild, gleitet von unten hinein)
        txt = min(1.0, max(0.0, (t - 0.85) / 0.4))
        if txt > 0:
            ease = 1 - (1 - txt) ** 3
            p.setOpacity(alpha * ease)
            ty = int(cy + size / 2 + min(w, h) * 0.05 + (1 - ease) * 18)
            p.drawPixmap(0, ty, prep["text"])
        p.end()


class DisplayPower(QObject):
    """Bildschirm aus- und wieder einschalten. Der Reihe nach: Hintergrundbeleuchtung (offizielles
    Display, DSI), wlopm (Wayland), xset (X11). Klappt nichts, bleibt nur das schwarze Bild."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.method = ""
        self.saved = {}

    @staticmethod
    def _write(path, value):
        try:
            with open(path, "w") as f:
                f.write(str(value))
            return True
        except OSError:
            return False

    def off(self):
        self.method, self.saved = "", {}
        for d in sorted(glob.glob("/sys/class/backlight/*")):
            bl = os.path.join(d, "bl_power")
            br = os.path.join(d, "brightness")
            if os.path.exists(bl) and self._write(bl, 4):          # 4 = aus
                self.saved[bl] = "0"
                self.method = "backlight"
            elif os.path.exists(br):
                try:
                    with open(br) as f:
                        old = f.read().strip()
                except OSError:
                    continue
                if self._write(br, 0):
                    self.saved[br] = old or "255"
                    self.method = "backlight"
        if self.method:
            return self.method
        if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wlopm"):
            QProcess.startDetached("wlopm", ["--off", "*"])
            self.method = "wlopm"
        elif os.environ.get("DISPLAY") and shutil.which("xset"):
            QProcess.startDetached("xset", ["dpms", "force", "off"])
            self.method = "xset"
        return self.method

    def on(self):
        if self.method == "backlight":
            for path, value in self.saved.items():
                self._write(path, value)
        elif self.method == "wlopm":
            QProcess.startDetached("wlopm", ["--on", "*"])
        elif self.method == "xset":
            QProcess.startDetached("xset", ["dpms", "force", "on"])
        self.method, self.saved = "", {}


class SleepOverlay(QWidget):
    """Schwarzer Vorhang im Ruhemodus. Der erste Tipp weckt nur – er löst nichts darunter aus."""
    wake_requested = pyqtSignal()
    woke = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(WA_STYLED_BG, True)
        self.setStyleSheet("background: black;")
        v = QVBoxLayout(self)
        v.addStretch(1)
        self.hint = plain_label("🌙  Ruhemodus\nZum Aufwecken antippen",
                                "color: rgba(255,255,255,90); font-size: 22px; background: transparent;")
        self.hint.setAlignment(ALIGN_CENTER)
        v.addWidget(self.hint)
        v.addStretch(1)
        self.hide()

    def mousePressEvent(self, event):
        self.wake_requested.emit()          # Bildschirm schon beim Drücken einschalten
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()
        self.hide()                         # erst beim Loslassen weg – so trifft der Tipp keine Kachel
        self.woke.emit()

    def mouseMoveEvent(self, event):
        event.accept()


class MainWindow(QMainWindow):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        SMOOTH_UI[0] = bool(cfg.get("smooth_transitions", True))
        self._closing = False
        self._resized_at = time.monotonic()
        self._startup_done = False
        self._startup_wait = 0
        self._warm_tries = 0
        self.procs = set()
        self.children_procs = []
        self.setWindowTitle("TouchDeck")
        icon_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "touchdeck.png")
        if os.path.isfile(icon_file):
            self.setWindowIcon(QIcon(icon_file))
        self.logos = LogoService(self)

        central = QWidget()
        self.setCentralWidget(central)
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        self.stack = SlideStack(smooth=cfg.get("smooth_transitions", True))
        lay.addWidget(self.stack)

        self.home = HomePage(cfg)
        self.stack.home = self.home
        self.web = WebArea(cfg.get("web_zoom", 0.8))
        self.editor = EditorPage(self.logos)
        self.spotify = SpotifyClient(self)
        self.spotify_page = SpotifyPage(self.spotify, self.web)
        self.tailscale = TailscaleService(self)
        self.hub = WidgetHub(self)
        self.docker_page = DockerPage(self.hub)
        self.printer_page = PrinterPage(self.hub)
        self.tailscale_page = TailscalePage(self.tailscale)
        for page in (self.home, self.web, self.editor, self.spotify_page, self.docker_page,
                     self.printer_page, self.tailscale_page):
            self.stack.addWidget(page)
        self.docker_page.home_requested.connect(self.go_home)
        self.printer_page.home_requested.connect(self.go_home)
        self.tailscale_page.home_requested.connect(self.go_home)
        self.tailscale.message.connect(self.toast)
        self.tailscale.changed.connect(self.home.dashboard.set_tailscale)
        self.home.dashboard.tailscale_requested.connect(self.open_tailscale)
        self.spotify_page.home_requested.connect(self.go_home)
        self.spotify.message.connect(self.toast)
        self.spotify.state_changed.connect(
            lambda _st: (setattr(self, "spotify_state_time", time.time()), self._update_media_bar()))
        self.stack.currentChanged.connect(self._page_changed)

        self.unlocked_until = 0.0
        self.pin_fails = 0
        self.pin_blocked_until = 0.0
        self.home.tile_tapped.connect(self.on_tile)
        self.home.tile_held.connect(lambda b: self.require_unlock(lambda: self.open_editor(b)))
        self.home.edit_requested.connect(self.toggle_edit)
        self.home.pin_requested.connect(self.set_pin)
        self.home.wipe_requested.connect(self.wipe_web_data)
        self.home.add_requested.connect(lambda: self.open_editor(None))
        self.home.fullscreen_requested.connect(self.toggle_fullscreen)
        self.home.exit_requested.connect(
            lambda: self.overlay.ask("TouchDeck beenden?", "Beenden",
                                     QApplication.instance().quit, danger=True))
        self.web.home_requested.connect(self.go_home)
        self.editor.saved.connect(self.on_saved)
        self.editor.cancelled.connect(self.go_home)
        self.editor.delete_requested.connect(self.on_delete)
        self.editor.move_requested.connect(self.on_move)
        self.home.reorder_requested.connect(self.on_reorder)

        self.overlay = Overlay(central)
        self.pinpad = PinPad(central)
        self.prompt = TextPrompt(central)
        self.toast_lbl = Toast(central)
        self.sleep_cover = SleepOverlay(central)          # liegt über allem
        self.splash = None
        if self.cfg.get("splash", True) and "--no-splash" not in sys.argv:
            self.splash = SplashOverlay(central)
            self.splash.under_source = lambda: render_widget(self.stack, WINDOW_BG)
            self.splash.finished.connect(self._after_splash)
            QTimer.singleShot(0, self.splash.start)
        self.display = DisplayPower(self)
        self.sleeping = False
        self.sleep_cover.wake_requested.connect(self.wake)
        self.sleep_cover.woke.connect(self._after_wake)
        self.home.sleep_requested.connect(self.sleep)

        # beendete Programme aufräumen (keine Zombie-Prozesse)
        self._reaper = QTimer(self)
        self._reaper.timeout.connect(self._reap)
        self._reaper.start(5000)

        if not cfg.get("auto_images_done"):
            self.logos.index_changed.connect(self._auto_images)

        # Musik-Leiste
        self.mpris_state = ("", "", "")
        self.mpris_details = {}
        self.mpris_pos_ms = 0
        self.mpris_pos_time = None
        self.spotify_state_time = time.time()
        self.volume = SystemVolume(self)
        self.media = MediaWatcher(self)
        self.media.changed.connect(self._media_changed)
        self.media.details.connect(self._media_details)
        self.home.dashboard.media_action.connect(self._media_action)
        card = self.home.dashboard.media
        card.playlists_requested.connect(self.spotify.load_playlists)
        card.playlist_chosen.connect(lambda uri, name: (self.spotify.play_context(uri), self.toast(f"▶ {name}"),
                                                        QTimer.singleShot(900, self._poll_media)))
        card.shelf.track_loader = self.spotify.load_playlist_items
        card.track_chosen.connect(lambda uri, t: (self.spotify.play_context(uri, t),
                                                  QTimer.singleShot(900, self._poll_media)))
        card.shuffle_chosen.connect(lambda uri, name: (self.spotify.shuffle_context(uri), self.toast(f"🔀 {name}"),
                                                       QTimer.singleShot(900, self._poll_media)))
        self.spotify.playlists_changed.connect(card.set_playlists)
        self.spotify.state_changed.connect(
            lambda st: (card.set_context(((st or {}).get("context") or {}).get("uri") or ""),
                        card.shelf.set_current_track(((st or {}).get("item") or {}).get("uri") or "")))
        self.spotify.login_changed.connect(lambda _ok: card.set_spotify(self.spotify.logged_in))
        card.set_spotify(self.spotify.logged_in)
        self.home.dashboard.volume_set.connect(self._set_volume)
        self.home.dashboard.weather_city_requested.connect(self._ask_city)
        self.home.page_changed.connect(lambda _i: self._page_changed(0))
        self._media_timer = QTimer(self)
        self._media_timer.timeout.connect(self._poll_media)
        self._media_timer.start(1000)
        self.home.media.action.connect(self._media_action)
        if self.spotify.logged_in:
            self._page_changed(0)
        self.spotify.login_changed.connect(lambda _ok: self._page_changed(0))
        self.spotify.playing_changed.connect(self._spotify_interval)

        # Live-Widgets, Wetter, Musik usw. starten – mit Startanimation erst, wenn das ruhige
        # Startbild zu sehen ist; die Animation läuft danach ungestört (siehe _startup)
        QTimer.singleShot(60 if self.splash is not None else 0, self._startup)

    def _startup(self):
        """Alles anstoßen, was beim Start Zeit kostet – und erst danach die Startanimation laufen
        lassen. Früher lief beides gleichzeitig und die Animation blieb auf dem Pi hängen."""
        if self._startup_done:
            return
        splash = self.splash if alive(self.splash) else None
        if splash is not None and time.monotonic() - self._resized_at < 0.15 and self._startup_wait < 12:
            self._startup_wait += 1                      # Fenstergröße steht noch nicht fest (Vollbild)
            QTimer.singleShot(60, self._startup)
            return
        self._startup_done = True
        if self.home._rebuild_timer.isActive():          # Kacheln jetzt anordnen, nicht mitten in der Animation
            self.home._rebuild_timer.stop()
            self.home.rebuild()
        self.hub.sync()
        self._page_changed(0)
        if self.cfg.get("media_bar", True):
            self.media.start()
        self._refresh_dashboard_weather()
        if self.spotify.logged_in:
            self.spotify.refresh_state()
        if splash is not None:
            QTimer.singleShot(0, splash.play)
        else:
            self._after_splash()

    def _after_splash(self):
        """Was warten kann, kommt erst, wenn die Startseite steht."""
        UI_READY[0] = True
        self.home.pager.prewarm(700)                     # Nachbarseiten fürs erste Wischen vorbereiten
        QTimer.singleShot(2500, self._fetch_missing_logos)
        if not self.cfg.get("auto_images_done"):
            QTimer.singleShot(1500, self.logos.ensure_index)
        if self.cfg.get("preload_web", True):
            prefetch_webengine_files()                   # Bibliotheken im Hintergrund von der SD-Karte lesen
            QTimer.singleShot(4000, self._idle_warmup)

    def _idle_warmup(self):
        """Browser-Teil vorladen, wenn gerade niemand tippt. Das Laden hält die Oberfläche auf dem Pi
        kurz an – das soll nicht mitten im Wischen oder in einer Animation passieren."""
        if self._closing or self.web._warm is not None or self.web.profile is not None:
            return
        busy = (time.monotonic() - LAST_INPUT[0] < 2.5
                or bool(QApplication.mouseButtons() & LEFT_BUTTON)
                or self.stack.layer.active() or self.home.pager.layer.active())
        if busy and self._warm_tries < 20:
            self._warm_tries += 1
            QTimer.singleShot(1500, self._idle_warmup)
            return
        self.web.warmup()

    def _auto_images(self, error):
        """Einmalig: allen Buttons ohne Bild ein passendes Logo oder Symbol geben."""
        try:
            self.logos.index_changed.disconnect(self._auto_images)
        except (TypeError, RuntimeError):
            pass
        changed = False
        for btn in self.cfg.get("buttons", []):
            img = btn.get("image") or ""
            ok = img.startswith("logo-") or (img and image_pixmap(img, 32) is not None)
            if not ok:
                btn["image"] = auto_image(btn, self.logos.names)
                changed = True
        if not error:
            self.cfg["auto_images_done"] = True
            changed = True
        if changed:
            try:
                save_config(self.cfg)
            except OSError:
                pass
            self._fetch_missing_logos()
            self.home.schedule_rebuild()

    def _media_changed(self, status, artist, title):
        self.mpris_state = (status, artist, title)

    def _media_details(self, info):
        old = self.mpris_details or {}
        if (info.get("title"), info.get("artist")) != (old.get("title"), old.get("artist")):
            self.mpris_pos_ms = 0
            self.mpris_pos_time = time.time()
        self.mpris_details = info
        self._update_media_bar()
        QTimer.singleShot(100, self._poll_media)

    def _media_source(self):
        """Spotify (über die Web-API) hat Vorrang, wenn dort gerade etwas läuft."""
        st = self.spotify.last_state or {}
        mp = getattr(self, "mpris_state", ("", "", ""))
        if st.get("item") and (st.get("is_playing") or mp[0] != "Playing"):
            return "spotify"
        if mp[1] or mp[2]:
            return "mpris"
        return None

    def _media_info(self):
        """Was gerade läuft, für die große Medien-Karte."""
        source = self._media_source()
        if source == "spotify":
            st = self.spotify.last_state or {}
            item = st.get("item") or {}
            album = item.get("album") or {}
            return {"source": "spotify", "playing": bool(st.get("is_playing")),
                    "title": item.get("name", ""),
                    "artist": ", ".join(a.get("name", "") for a in item.get("artists") or []),
                    "album": album.get("name", ""),
                    "cover": _best_image(album.get("images") or item.get("images"), 300),
                    "duration": item.get("duration_ms"), "progress": st.get("progress_ms"),
                    "stamp": self.spotify_state_time,
                    "volume": (st.get("device") or {}).get("volume_percent")}
        if source == "mpris":
            d = self.mpris_details or {}
            try:
                length_ms = int(int(d.get("length") or 0) / 1000)
            except (TypeError, ValueError):
                length_ms = 0
            playing = d.get("status") == "Playing"
            return {"source": "mpris", "playing": playing, "title": d.get("title", ""),
                    "artist": d.get("artist", ""), "album": d.get("album", ""),
                    "cover": d.get("artUrl", ""), "duration": length_ms,
                    "progress": self.mpris_pos_ms, "stamp": self.mpris_pos_time if playing else None,
                    "player": d.get("player", "")}
        return None

    def _update_media_bar(self):
        info = self._media_info()
        card = self.home.dashboard.media
        card.set_media(info)
        if info and info.get("source") == "spotify":
            dev = (self.spotify.last_state or {}).get("device") or {}
            allowed = dev.get("supports_volume", True) is not False
            card.set_volume_allowed(allowed)
            if allowed and info.get("volume") is not None:
                card.set_volume(info["volume"])
        else:
            card.set_volume_allowed(self.volume.tool is not None)
        source = self._media_source()
        if source == "spotify":
            st = self.spotify.last_state
            item = st["item"]
            artist = ", ".join(a.get("name", "") for a in item.get("artists") or [])
            self.home.media.update_media("Playing" if st.get("is_playing") else "Paused",
                                         artist, item.get("name", ""))
        elif source == "mpris":
            self.home.media.update_media(*self.mpris_state)
        else:
            self.home.media.update_media("", "", "")

    def _media_action(self, action):
        source = self._media_source()
        if source == "spotify" or (source is None and self.spotify.logged_in):
            {"previous": self.spotify.previous, "next": self.spotify.next,
             "play-pause": self.spotify.play_pause}[action]()
        else:
            MediaWatcher.command("play-pause" if action == "play-pause" else action)
        QTimer.singleShot(600, self._poll_media)

    def _set_volume(self, percent):
        if self._media_source() == "spotify":
            self.spotify.set_volume(percent)
        else:
            self.volume.set(percent)

    def _poll_media(self):
        """Position (MPRIS), Lautstärke, Grafiktakt und Ping fürs Dashboard holen."""
        if not (self.stack.currentWidget() is self.home and self.home.on_dashboard()):
            return
        if self._media_source() == "mpris" and (self.mpris_details or {}).get("status") == "Playing":
            proc = QProcess(self)

            def done(*_a, p=proc):
                if self._closing:
                    return
                try:
                    self.mpris_pos_ms = int(float(bytes(p.readAllStandardOutput()).decode().strip()) * 1000)
                    self.mpris_pos_time = time.time()
                    self._update_media_bar()
                except (ValueError, RuntimeError):
                    pass
                p.deleteLater()
            proc.finished.connect(done)
            proc.start("playerctl", [f"--player={MEDIA_PLAYERS}", "position"])
        self._poll_n = getattr(self, "_poll_n", 0) + 1
        if self._poll_n % 5 == 1 and self._media_source() != "spotify":
            self.volume.get(self.home.dashboard.media.set_volume)
        if self._poll_n % 10 == 1:
            self._poll_gpu()
            self.hub.ping("1.1.1.1", 443, self.home.dashboard.set_ping)
        if self._poll_n % 900 == 1:
            self._refresh_dashboard_weather()

    def _poll_gpu(self):
        if not shutil.which("vcgencmd"):
            return
        proc = QProcess(self)

        def done(*_a, p=proc):
            if self._closing:
                return
            try:
                out = bytes(p.readAllStandardOutput()).decode(errors="replace")
            except RuntimeError:
                return
            m = re.search(r"=(\d+)", out)
            self.home.dashboard.set_gpu(int(m.group(1)) / 1e6 if m else None)
            p.deleteLater()
        proc.finished.connect(done)
        proc.start("vcgencmd", ["measure_clock", "v3d"])

    def _refresh_dashboard_weather(self):
        city = (self.cfg.get("dashboard") or {}).get("city") or "Rostock"
        self.hub.weather_for(city, self.home.dashboard.set_weather)

    def _ask_city(self):
        current = (self.cfg.get("dashboard") or {}).get("city") or "Rostock"

        def done(text):
            text = text.strip()
            if not text:
                return
            self.cfg.setdefault("dashboard", {})["city"] = text
            try:
                save_config(self.cfg)
            except OSError:
                pass
            self.home.dashboard.set_weather(None)
            self.home.dashboard.w_line1.setText("Wetter wird geladen …")
            self._refresh_dashboard_weather()
        self.prompt.ask("Ort für das Wetter", current, done)

    def _page_changed(self, _index):
        """Spotify oft abfragen, wenn die Seite offen ist – sonst selten (spart Anfragen)."""
        self.hub.set_visible(self.stack.currentWidget() is self.home)
        current = self.stack.currentWidget()
        # Tailscale: auf der eigenen Seite oft abfragen, auf der Startseite alle 30 s, sonst gar nicht
        self.tailscale.set_interval(4000 if current is self.tailscale_page else
                                    30000 if current is self.home else 0)
        self._spotify_interval()

    def _spotify_interval(self, *_args):
        """Spotify so selten wie möglich fragen: Der Fortschritt läuft auf dem Pi selbst weiter.
        Läuft Musik: Spotify-Seite 4 s, Startseite 6 s, sonst 15 s. Pausiert/nichts: 20–30 s."""
        if not self.spotify.logged_in or getattr(self, "sleeping", False):
            self.spotify.poll.stop()
            return
        page = self.stack.currentWidget()
        playing = bool((self.spotify.last_state or {}).get("is_playing"))
        if page is self.spotify_page:
            ms = 4000 if playing else 20000
        elif page is self.home and self.home.on_dashboard():
            ms = 6000 if playing else 20000
        else:
            ms = 15000 if playing else 30000
        if self.spotify.poll.interval() != ms or not self.spotify.poll.isActive():
            self.spotify.poll.start(ms)

    # -- Allgemein ---------------------------------------------------------

    def toast(self, text):
        self.toast_lbl.show_text(text)

    # -- Ruhemodus -------------------------------------------------------------

    def sleep(self):
        """Bildschirm aus und alle Abfragen anhalten, bis jemand auf den Bildschirm tippt."""
        if self.sleeping:
            return
        self.sleeping = True
        self.home.dragger.cancel()
        self.sleep_cover.setGeometry(self.centralWidget().rect())
        self.sleep_cover.hint.show()
        self.sleep_cover.show()
        self.sleep_cover.raise_()
        # erst schwarz zeichnen, dann Beleuchtung aus; Hinweis nach ein paar Sekunden ausblenden
        QTimer.singleShot(600, lambda: self.sleeping and self.display.off())
        QTimer.singleShot(4000, lambda: self.sleeping and self.sleep_cover.hint.hide())
        self.hub.set_visible(False)
        self.spotify.poll.stop()
        self._media_timer.stop()
        self.tailscale.set_interval(0)

    def wake(self):
        if not self.sleeping:
            return
        self.sleeping = False
        self.display.on()
        self.sleep_cover.hint.hide()

    def _after_wake(self):
        self.sleep_cover.hide()
        self._media_timer.start(1000)
        self._page_changed(None)          # Abfragen wieder wie vorher starten
        if self.spotify.logged_in:
            QTimer.singleShot(300, self.spotify.refresh_state)

    # -- Schutz per PIN ------------------------------------------------------

    def require_unlock(self, then):
        """Bearbeiten nur nach PIN (wenn eine gesetzt ist)."""
        if not self.cfg.get("pin") or time.time() < self.unlocked_until:
            then()
            return
        wait = int(self.pin_blocked_until - time.time())
        if wait > 0:
            self.toast(f"Zu viele falsche Versuche – bitte {wait} s warten")
            return

        def check(pin):
            if check_pin(pin, self.cfg["pin"]):
                self.pin_fails = 0
                self.unlocked_until = time.time() + 300
                then()
            else:
                self.pin_fails += 1
                if self.pin_fails >= 5:
                    self.pin_fails = 0
                    self.pin_blocked_until = time.time() + 60
                    self.toast("Zu viele falsche Versuche – 60 Sekunden gesperrt")
                else:
                    self.pinpad.ask("PIN eingeben", check, message="Falsche PIN")
        self.pinpad.ask("PIN eingeben", check)

    def toggle_edit(self):
        if self.home.edit_mode:
            self.home.set_edit_mode(False)
            self.unlocked_until = 0.0
        else:
            self.require_unlock(lambda: (self.home.set_edit_mode(True),
                                         self.toast("Antippen = bearbeiten · kurz halten und ziehen = verschieben")))

    def set_pin(self):
        has_pin = bool(self.cfg.get("pin"))

        def first(pin):
            if not pin:
                self.cfg.pop("pin", None)
                self._persist()
                self.toast("PIN entfernt – Bearbeiten ist jetzt ohne PIN möglich")
                return
            self.pinpad.ask("PIN wiederholen", lambda again: self._save_pin(pin, again))

        title = "Neue PIN (4–8 Ziffern)"
        if has_pin:
            title += "\nLeer lassen und ✓ = PIN entfernen"
        self.pinpad.ask(title, first, allow_empty=has_pin)

    def _save_pin(self, pin, again):
        if pin != again:
            self.toast("Die PINs stimmen nicht überein – bitte nochmal")
            return
        self.cfg["pin"] = hash_pin(pin)
        self._persist()
        self.toast("PIN gespeichert – Bearbeiten ist jetzt geschützt")

    def wipe_web_data(self):
        def really():
            self.web.clear_data()
            self.toast("Logins und Seitendaten gelöscht")
        self.overlay.ask("Alle gespeicherten Logins, Cookies und Seitendaten der Webseiten löschen?",
                         "Löschen", really, danger=True)

    def set_fullscreen(self, on):
        app = QApplication.instance()
        if on:
            self.showFullScreen()
            if self.cfg.get("hide_cursor") and app.overrideCursor() is None:
                app.setOverrideCursor(BLANK_CURSOR)
        else:
            while app.overrideCursor() is not None:
                app.restoreOverrideCursor()
            self.showNormal()
            self.showMaximized()

    def toggle_fullscreen(self):
        self.set_fullscreen(not self.isFullScreen())

    def go_home(self):
        self.stack.setCurrentWidget(self.home)

    def _fetch_missing_logos(self):
        """Logos der vorhandenen Buttons nachladen (z. B. beim ersten Start)."""
        for btn in self.cfg.get("buttons", []):
            image = btn.get("image") or ""
            if image.startswith("logo-") and image.endswith(".png"):
                if not os.path.isfile(os.path.join(ICON_DIR, image)):
                    slug = image[5:-4]
                    self.logos.fetch(slug, lambda path: path and self.home.schedule_rebuild())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._resized_at = time.monotonic()
        splash = getattr(self, "splash", None)
        if alive(splash) and splash.isVisible():
            splash.setGeometry(self.centralWidget().rect())
        if self.sleep_cover.isVisible():
            self.sleep_cover.setGeometry(self.centralWidget().rect())
        if self.overlay.isVisible():
            self.overlay.sync()
        if self.pinpad.isVisible():
            self.pinpad.setGeometry(self.centralWidget().rect())
        if self.prompt.isVisible():
            self.prompt.setGeometry(self.centralWidget().rect())

    def keyPressEvent(self, event):
        if self.sleep_cover.isVisible():          # Tastatur weckt auch
            self.wake()
            self._after_wake()
            return
        key = _ival(event.key())
        if key == _ival(KEY_Q) and (event.modifiers() & CTRL_MOD):
            QApplication.instance().quit()
        elif key == _ival(KEY_F11):
            self.toggle_fullscreen()
        elif key in (_ival(_enum(Qt, "Key", "Key_Left")), _ival(_enum(Qt, "Key", "Key_Right"))) \
                and self.stack.currentWidget() is self.home:
            step = 1 if key == _ival(_enum(Qt, "Key", "Key_Right")) else -1
            self.home.pager.go(self.home.pager.index + step, step)
        elif key == _ival(KEY_ESCAPE):
            if self.prompt.isVisible():
                self.prompt.hide()
            elif self.pinpad.isVisible():
                self.pinpad.hide()
            elif self.overlay.isVisible():
                self.overlay.hide()
            elif self.stack.currentWidget() is not self.home:
                self.go_home()
            elif self.isFullScreen():
                self.set_fullscreen(False)
        else:
            super().keyPressEvent(event)

    def shutdown(self):
        self._closing = True
        if self.display.method:
            self.display.on()                 # nie mit dunklem Bildschirm beenden
        self.tailscale.shutdown()
        self.hub.shutdown()
        self.media.stop()
        self.web.drop_all()

    # -- Buttons ausführen -------------------------------------------------

    def on_tile(self, btn):
        if self.home.edit_mode:
            self.open_editor(btn)
            return
        typ = btn.get("type")
        if typ == "web":
            self.web.open(btn)
            if self.web.current:
                self.stack.setCurrentWidget(self.web)
        elif typ == "spotify":
            self.spotify_page.open()
            self.stack.setCurrentWidget(self.spotify_page)
        elif typ == "stats":
            self.toast("📊 " + self.hub.stats_text())
        elif typ == "clock":
            now = datetime.now()
            self.toast(f"🕒 {WEEKDAYS[now.weekday()]}, {now.day}. {MONTHS[now.month - 1]} {now.year}"
                       f" · KW {now.isocalendar()[1]}")
        elif typ == "weather":
            self.hub.refresh_weather(btn, announce=True)
        elif typ == "check":
            if "://" in (btn.get("target") or ""):
                self.web.open(btn)
                if self.web.current:
                    self.stack.setCurrentWidget(self.web)
            else:
                self.hub.check(btn)
                self.toast("Prüfe …")
        elif typ == "docker":
            self.docker_page.open(btn)
            self.stack.setCurrentWidget(self.docker_page)
        elif typ == "timer":
            self.hub.toggle_timer(btn)
        elif typ == "printer":
            self.printer_page.open(btn)
            self.stack.setCurrentWidget(self.printer_page)
        elif typ == "tailscale":
            self.open_tailscale()
        elif typ == "earnwatch":
            self.open_earnwatch(btn)
        elif typ == "claude":
            self.toast(self.hub.claude_text())
        elif typ == "sleep":
            self.sleep()
        elif typ == "app":
            self.launch_app(btn)
        elif typ == "cmd":
            if btn.get("confirm"):
                self.overlay.ask(f"„{btn.get('name')}“ wirklich ausführen?", "Ausführen",
                                 lambda b=btn: self.run_cmd(b), danger=True)
            else:
                self.run_cmd(btn)

    def open_earnwatch(self, btn):
        """EarnWatch selbst in TouchDeck öffnen – nur die Adresse, der Widget-Schlüssel bleibt draußen."""
        parsed = parse_earnwatch_target(btn.get("target"))
        if not parsed:
            self.toast("EarnWatch: lange drücken und „Adresse Schlüssel“ eintragen")
            return
        self.hub.refresh_earnwatch(btn)
        page = dict(btn, type="web", target=parsed[0] + "/", kiosk=False)
        self.web.open(page)
        if self.web.current:
            self.stack.setCurrentWidget(self.web)

    def open_tailscale(self):
        self.tailscale_page.open()
        self.stack.setCurrentWidget(self.tailscale_page)

    def launch_app(self, btn):
        try:
            args = shlex.split(btn.get("target", ""))
        except ValueError:
            self.toast("Programmaufruf ist fehlerhaft (Anführungszeichen?)")
            return
        if not args:
            return
        args = resolve_program(args)
        if args[0] in ("chromium", "chromium-browser") and not shutil.which(args[0]):
            self.toast("Chromium ist nicht installiert – im Terminal: sudo apt install chromium")
            return
        log_path = os.path.join(CACHE_DIR, "start.log")
        try:
            private_dir(CACHE_DIR)
            log = open(log_path, "wb")
        except OSError:
            log = subprocess.DEVNULL
        try:
            proc = subprocess.Popen(
                args, start_new_session=True, stdin=subprocess.DEVNULL,
                stdout=log, stderr=log, env=clean_env())
        except FileNotFoundError:
            self.toast(f"Programm nicht gefunden: {args[0]}")
            return
        except OSError as exc:
            self.toast(f"Start fehlgeschlagen: {exc}")
            return
        finally:
            if log is not subprocess.DEVNULL:
                log.close()
        self.children_procs.append(proc)
        if self.isFullScreen():
            self.set_fullscreen(False)  # damit das neue Fenster nicht hinter TouchDeck landet
        self.toast(f"{btn.get('name', '')} wird gestartet …")
        QTimer.singleShot(6000, lambda p=proc, b=btn: self._check_started(p, b, log_path))

    def _check_started(self, proc, btn, log_path):
        """Wenn ein Programm sofort mit Fehler endet, die Meldung anzeigen."""
        code = proc.poll()
        if code is None or code == 0:
            return
        last = ""
        try:
            with open(log_path, encoding="utf-8", errors="replace") as f:
                lines = [ln.strip() for ln in f if ln.strip()]
            last = lines[-1] if lines else ""
        except OSError:
            pass
        if len(last) > 100:
            last = last[:97] + "…"
        self.toast(f"✗ {btn.get('name', '')} ist nicht gestartet (Fehler {code})"
                   + (f": {last}" if last else ""))

    def _reap(self):
        self.children_procs = [p for p in self.children_procs if p.poll() is None]

    def run_cmd(self, btn):
        proc = QProcess(self)
        proc.setProcessChannelMode(MERGED_CHANNELS)
        env = QProcessEnvironment.systemEnvironment()
        env.remove("QTWEBENGINE_CHROMIUM_FLAGS")
        proc.setProcessEnvironment(env)
        self.procs.add(proc)
        proc.finished.connect(lambda *a, p=proc, b=btn: self._cmd_done(p, b))
        proc.errorOccurred.connect(lambda err, p=proc, b=btn: self._cmd_error(p, b, err))
        # pipefail: ein Fehler irgendwo in einer Befehlskette zählt als Fehler
        proc.start("/bin/bash", ["-o", "pipefail", "-c", btn.get("target", "")])
        self.toast(f"{btn.get('name', '')} läuft …")
        QTimer.singleShot(120000, lambda p=proc: self._cmd_timeout(p))

    def _cmd_done(self, proc, btn):
        if proc not in self.procs:
            return
        out = bytes(proc.readAll()).decode("utf-8", errors="replace").strip()
        last = out.splitlines()[-1].strip() if out else ""
        if len(last) > 90:
            last = last[:87] + "…"
        code = proc.exitCode()
        ok = proc.exitStatus() == NORMAL_EXIT and code == 0
        name = btn.get("name", "")
        if ok:
            self.toast(f"✓ {name}" + (f": {last}" if last else ""))
        else:
            self.toast(f"✗ {name} (Fehler {code})" + (f": {last}" if last else ""))
        self.procs.discard(proc)
        proc.deleteLater()

    def _cmd_error(self, proc, btn, err):
        if err == FAILED_TO_START and proc in self.procs:
            self.toast(f"✗ {btn.get('name', '')}: konnte nicht gestartet werden")
            self.procs.discard(proc)
            proc.deleteLater()

    def _cmd_timeout(self, proc):
        if proc in self.procs and proc.state() != NOT_RUNNING:
            proc.kill()
            self.toast("Befehl hat zu lange gedauert und wurde abgebrochen")

    # -- Bearbeiten --------------------------------------------------------

    def open_editor(self, btn):
        self.editor.load(btn)
        self.stack.setCurrentWidget(self.editor)
        QTimer.singleShot(50, self.editor.focus_name)

    def _index(self, bid):
        for i, b in enumerate(self.cfg["buttons"]):
            if b.get("id") == bid:
                return i
        return -1

    def _persist(self):
        try:
            save_config(self.cfg)
        except OSError as exc:
            self.toast(f"Speichern fehlgeschlagen: {exc}")
        self.home.rebuild()
        self.hub.sync()

    def on_saved(self, data):
        idx = self._index(data["id"])
        if idx >= 0:
            self.cfg["buttons"][idx] = data
        elif data.get("type") == "earnwatch":
            self.cfg["buttons"].insert(0, data)   # neu: oben auf die erste App-Seite (Seite 2)
        else:
            self.cfg["buttons"].append(data)
        self.web.drop(data["id"])  # geänderte Adresse beim nächsten Öffnen neu laden
        self._persist()
        self.go_home()
        self.toast("Gespeichert")

    def on_delete(self, bid):
        def really():
            idx = self._index(bid)
            if idx >= 0:
                del self.cfg["buttons"][idx]
            self.web.drop(bid)
            self._persist()
            self.go_home()
            self.toast("Gelöscht")
        self.overlay.ask("Diesen Button wirklich löschen?", "Löschen", really, danger=True)

    def on_reorder(self, ids):
        by_id = {b.get("id"): b for b in self.cfg["buttons"]}
        if sorted(ids) != sorted(by_id):
            return
        self.cfg["buttons"] = [by_id[i] for i in ids]
        self._persist()

    def on_move(self, bid, delta):
        idx = self._index(bid)
        new = idx + delta
        buttons = self.cfg["buttons"]
        if idx < 0 or not 0 <= new < len(buttons):
            return
        buttons[idx], buttons[new] = buttons[new], buttons[idx]
        self._persist()
        self.toast(f"Jetzt an Position {new + 1}")


def _wipe_and_protect_web_data():
    """Browserdaten nur für den eigenen Benutzer lesbar – und auf Wunsch ganz löschen."""
    data = QStandardPaths.writableLocation(_enum(QStandardPaths, "StandardLocation", "AppDataLocation"))
    cache = QStandardPaths.writableLocation(_enum(QStandardPaths, "StandardLocation", "CacheLocation"))
    flag = os.path.join(CACHE_DIR, "wipe-web-data")
    if os.path.exists(flag):
        for base in (data, cache):
            if base:
                shutil.rmtree(os.path.join(base, "QtWebEngine"), ignore_errors=True)
        try:
            os.remove(flag)
        except OSError:
            pass
    for base in (data, cache):
        if base and os.path.isdir(base):
            try:
                os.chmod(base, 0o700)
            except OSError:
                pass


ERROR_LOG = os.path.join(CACHE_DIR, "fehler.log")
CRASH_LOG = os.path.join(CACHE_DIR, "absturz.log")


def log_error(_where=""):
    """Gerade abgefangenen Fehler ins Fehlerprotokoll schreiben – die App läuft weiter."""
    etype, value, tb = sys.exc_info()
    if etype is not None:
        sys.excepthook(etype, value, tb)


def install_error_log():
    """Unerwartete Fehler aufschreiben statt die App zu beenden (PyQt beendet sonst sofort)."""
    try:
        private_dir(CACHE_DIR)
    except OSError:
        pass
    try:
        import faulthandler
        crash = open(CRASH_LOG, "a", encoding="utf-8")    # bleibt offen: für harte Abstürze
        faulthandler.enable(crash)
    except (OSError, ImportError, RuntimeError):
        pass

    def hook(etype, value, tb):
        text = "".join(traceback.format_exception(etype, value, tb))
        sys.stderr.write(text)
        try:
            if os.path.isfile(ERROR_LOG) and os.path.getsize(ERROR_LOG) > 512 * 1024:
                os.replace(ERROR_LOG, ERROR_LOG + ".alt")
            with open(ERROR_LOG, "a", encoding="utf-8") as f:
                f.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} · TouchDeck {__version__}\n{text}\n")
        except OSError:
            pass

    sys.excepthook = hook


def main():
    if hasattr(os, "geteuid") and os.geteuid() == 0 and "--allow-root" not in sys.argv:
        sys.stderr.write("TouchDeck bitte als normaler Benutzer starten, nicht als root/mit sudo.\n"
                         "(Als root wäre der Schutz des eingebauten Browsers abgeschaltet.)\n")
        sys.exit(1)
    install_error_log()
    windowed = "--windowed" in sys.argv
    QApplication.setAttribute(AA_SHARE_GL)
    app = QApplication(sys.argv)
    app.setApplicationName("TouchDeck")
    _wipe_and_protect_web_data()
    app.setStyleSheet(APP_STYLE)
    setup_icon_theme()

    cfg = load_config()
    if os.path.isfile(CONFIG_FILE):
        try:
            os.chmod(CONFIG_FILE, 0o600)
            os.chmod(CONFIG_DIR, 0o700)
        except OSError:
            pass
    win = MainWindow(cfg)
    app.aboutToQuit.connect(win.shutdown)

    if windowed:
        win.resize(800, 480)
        win.show()
    elif cfg.get("start_fullscreen") or "--fullscreen" in sys.argv:
        win.set_fullscreen(True)
    else:
        win.resize(800, 480)
        win.showMaximized()

    rc = app.exec()
    del win
    sys.exit(rc)


if __name__ == "__main__":
    main()
