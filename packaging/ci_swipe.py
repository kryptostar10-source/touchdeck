#!/usr/bin/env python3
"""Ubuntu-Test mit echtem (virtuellem) Bildschirm für GitHub.

TouchDeck startet so, wie install.sh es eingerichtet hat, im Vollbild mit dem animierten Hintergrund
„Polarlicht“. Mit echten Maus-Eingaben (xdotool, 120 pro Sekunde wie ein Touchscreen) wird hin und her
gewischt – normal, langsam, schnell und mit Anhalten mitten im Wischen. TouchDeck schreibt dabei jedes
gezeichnete Bild mit (TOUCHDECK_BENCH). Danach wird ein Teil davon als Video aufgenommen.

    python3 packaging/ci_swipe.py PYTHON AUSGABEORDNER [BILDSCHIRM, z. B. 1920x1080] [--wayland]

Mit --wayland läuft TouchDeck unter Wayland (wie in der normalen Ubuntu-Sitzung) auf einem Weston ohne
Bildschirm. Dort gibt es kein xdotool – TouchDeck wischt dann selbst (TOUCHDECK_BENCH_SWIPES), gemessen wird
genauso. Eine Aufnahme gibt es dabei nicht.

Ergebnis: AUSGABEORDNER/bericht.json, die Messwerte im Protokoll und die Aufnahme als TDBILD-Zeilen.
Endet mit Fehler, wenn ein Bild zu spät kam (Ruckler) oder das Video nicht lief.
"""
import base64
import itertools
import json
import os
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), "touchdeck.py")
DISPLAY = ":99"


def demo_config():
    """Kacheln wie im echten Leben: Live-Kacheln (Uhr, Systemwerte, Docker, Tailscale) und viele Links."""
    colors = ["#2563eb", "#16a34a", "#ea580c", "#7c3aed", "#0d9488", "#db2777", "#ca8a04", "#dc2626"]
    icons = ["🌐", "🎵", "🐳", "🖥️", "📁", "⚙️", "📊", "🎮", "📷", "🔔"]
    buttons = [
        {"id": "w1", "name": "Uhr", "icon": "🕒", "image": "", "color": "#334155", "type": "clock",
         "target": "clock", "size": "2x1"},
        {"id": "w2", "name": "PC-Status", "icon": "📊", "image": "builtin:chip", "color": "#0f766e",
         "type": "stats", "target": "stats", "size": "2x1"},
        {"id": "w3", "name": "Docker", "icon": "🐳", "image": "", "color": "#1d4ed8", "type": "docker",
         "target": "", "size": "1x1"},
        {"id": "w4", "name": "Tailscale", "icon": "🔗", "image": "", "color": "#334155", "type": "tailscale",
         "target": "tailscale", "size": "1x1"},
    ]
    for i in range(44):
        buttons.append({"id": f"t{i:02d}", "name": f"Kachel {i + 1}", "icon": icons[i % len(icons)], "image": "",
                        "color": colors[i % len(colors)], "type": "web", "target": "https://example.org/",
                        "confirm": False, "size": "2x1" if i % 11 == 0 else "1x1"})
    return {"theme": {"wall": "polarlicht-a", "motion": "smooth", "effect": "none", "dim": 25, "tiles": "glass",
                      "home_wall": True, "font": True},
            "dashboard": {"enabled": True, "city": "Rostock"},
            "splash": False, "start_fullscreen": True, "hide_cursor": False, "preload_web": False,
            "media_bar": False, "spotify_added": True, "auto_images_done": True, "widgets_added": True,
            "phonebox_added": True, "dashboard_v3": True, "tailscale_added": True, "buttons": buttons}


def xdo(*args, env=None, timeout=60):
    subprocess.run(["xdotool", *[str(a) for a in args]], check=True, timeout=timeout, env=env)


def swipe(env, x0, x1, dur, hold=0.0, y=600, hz=120, flick=True):
    """Ein Wischer wie mit dem Daumen: Finger auf, beschleunigen, loslassen – bei flick=True noch in voller
    Bewegung (wie meistens), sonst erst abbremsen und still stehen, dann loslassen."""
    steps = max(2, int(dur * hz))
    args = ["mousemove", x0, y, "mousedown", 1]
    for i in range(1, steps + 1):
        t = i / steps
        e = t * t * (2.2 - 1.2 * t) if flick else t * t * (3 - 2 * t)
        args += ["sleep", f"{1 / hz:.4f}", "mousemove", round(x0 + (x1 - x0) * e), y]
        if hold and i == steps // 2:
            args += ["sleep", f"{hold:.3f}"]          # Finger bleibt mitten im Wischen stehen
    args += ["sleep", "0.012", "mouseup", 1]
    xdo(*args, env=env)


def plan(w):
    """(Art, von, bis, Dauer, Anhalten, loslassen in Bewegung)"""
    a, b = int(w * 0.78), int(w * 0.20)
    return [("normal", a, b, 0.35, 0.0, True), ("normal", b, a, 0.35, 0.0, True),
            ("normal", a, b, 0.30, 0.0, True), ("normal", b, a, 0.30, 0.0, True),
            ("langsam", a, b - 60, 1.2, 0.0, False), ("langsam", b - 60, a, 1.2, 0.0, False),
            ("schnell", a - 100, b + 300, 0.12, 0.0, True), ("schnell", b + 300, a - 100, 0.12, 0.0, True),
            ("mit Anhalten", a, b, 0.6, 0.6, False), ("mit Anhalten", b, a, 0.6, 0.6, False),
            ("kurz", a, a - 260, 0.25, 0.0, False), ("kurz", a - 260, a, 0.25, 0.0, False),
            ("normal", a, b, 0.35, 0.0, True), ("normal", b, a, 0.35, 0.0, True)]


def read_log(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split(" ", 2)
            if len(parts) < 2:
                continue
            try:
                rows.append((parts[0], float(parts[1]), parts[2] if len(parts) > 2 else ""))
            except ValueError:
                pass
    return rows


def pct(values, q):
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, round(q / 100 * (len(s) - 1)))]


def analyse(rows, t0, t1):
    """Wischen zwischen t0 und t1 auswerten (Zeiten: CLOCK_MONOTONIC, gleich für Test und App)."""
    rows = [r for r in rows if t0 <= r[1] <= t1]
    info = {}
    frame_ms = 16.67
    sessions = []                         # [start, settle, ende]
    cur = None
    for kind, t, rest in rows:
        if kind == "S":
            cur = [t, None, None]
            try:
                frame_ms = float(rest.split()[0])
            except (ValueError, IndexError):
                pass
        elif kind == "A" and cur is not None and cur[1] is None:
            cur[1] = t
        elif kind == "E" and cur is not None:
            cur[2] = t
            sessions.append(cur)
            cur = None
    late_limit = 2 * frame_ms             # ein ganzer Bildschirm-Takt ausgefallen = Ruckler
    paints = [(t, rest) for kind, t, rest in rows if kind == "L"]
    moves = [t for kind, t, _ in rows if kind == "M"]
    video = [t for kind, t, _ in rows if kind == "V"]
    lat, anim_gaps, per_session = [], [], []
    for s, a, e in sessions:
        a = a or e
        ps = [t for t, _ in paints if s <= t <= e]
        # Finger bewegt sich: wie lange, bis die Bewegung auf dem Bildschirm ist?
        for tm in [t for t in moves if s <= t < a]:
            nxt = next((t for t in ps if t >= tm), None)
            if nxt is not None:
                lat.append((nxt - tm) * 1000)
        # Ausrollen nach dem Loslassen: gleichmäßig?
        pa = [t for t in ps if t >= a]
        gaps = [(y - x) * 1000 for x, y in itertools.pairwise(pa)]
        anim_gaps += gaps
        vids = [t for t in video if s <= t <= e]
        per_session.append({"dauer_ms": round((e - s) * 1000), "bilder": len(ps),
                            "videobilder": len(vids)})
    swipe_time = sum(e - s for s, _a, e in sessions)
    in_swipe = sum(1 for t in video if any(s <= t <= e for s, _a, e in sessions))
    paint_ms = [float(rest.split()[0]) for _t, rest in paints if rest]
    idle_u = [float(rest) for kind, t, rest in rows if kind == "U" and rest
              and not any(s - 0.05 <= t <= e + 0.05 for s, _a, e in sessions)]
    conv = [float(rest) for kind, _t, rest in rows if kind == "C" and rest]
    work = [float(rest) for kind, _t, rest in rows if kind == "V" and rest]
    idle_time = (t1 - t0) - swipe_time
    vgaps = [(y - x) * 1000 for x, y in itertools.pairwise(video)]
    vgaps_swipe = [(y - x) * 1000 for x, y in itertools.pairwise(video)
                   if any(s <= x and y <= e for s, _a, e in sessions)]
    late_moves = sum(1 for x in lat if x > late_limit)
    late_anim = sum(1 for x in anim_gaps if x > late_limit)
    info.update({
        "wischer": len(sessions), "takt_ms": round(frame_ms, 2),
        "finger_bis_bild_ms": {"median": round(pct(lat, 50), 1), "p95": round(pct(lat, 95), 1),
                               "max": round(max(lat or [0]), 1), "zu_spaet": late_moves, "anzahl": len(lat)},
        "ausrollen_bildabstand_ms": {"median": round(pct(anim_gaps, 50), 1), "p95": round(pct(anim_gaps, 95), 1),
                                     "max": round(max(anim_gaps or [0]), 1), "zu_spaet": late_anim,
                                     "ueber_1_5_takte": sum(1 for x in anim_gaps if x > 1.5 * frame_ms),
                                     "anzahl": len(anim_gaps)},
        "zeichnen_ms": {"median": round(pct(paint_ms, 50), 2), "p95": round(pct(paint_ms, 95), 2),
                        "max": round(max(paint_ms or [0]), 2)},
        "video_beim_wischen_pro_s": round(in_swipe / swipe_time, 1) if swipe_time else 0,
        "video_sonst_pro_s": round((len(video) - in_swipe) / idle_time, 1) if idle_time > 0 else 0,
        "video_bildabstand_ms": {"median": round(pct(vgaps, 50), 1), "p95": round(pct(vgaps, 95), 1),
                                 "max": round(max(vgaps or [0]), 1),
                                 "beim_wischen_max": round(max(vgaps_swipe or [0]), 1),
                                 "ueber_2_bilder": sum(1 for x in vgaps if x > 2.2 * 1000 / 24)},
        "video_umwandeln_ms": {"median": round(pct(conv, 50), 2), "p95": round(pct(conv, 95), 2),
                               "max": round(max(conv or [0]), 2)},
        "video_zuschneiden_ms_thread": {"median": round(pct(work, 50), 2), "p95": round(pct(work, 95), 2)},
        "neuzeichnen_ohne_wischen_ms": {"median": round(pct(idle_u, 50), 2), "p95": round(pct(idle_u, 95), 2),
                                        "max": round(max(idle_u or [0]), 2), "anzahl": len(idle_u)},
        "wischer_einzeln": per_session,
    })
    info["ruckler"] = late_moves + late_anim
    return info


def emit_file(path, tag):
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    print(f"TDBILD-START {tag} {len(data)}")
    for i in range(0, len(data), 4000):
        print("TDBILD " + data[i:i + 4000])
    print(f"TDBILD-ENDE {tag}", flush=True)


def wait_file(path, proc, seconds, what):
    t = time.monotonic()
    while not os.path.exists(path):
        if proc.poll() is not None:
            raise RuntimeError(f"TouchDeck hat sich beendet (Code {proc.returncode})")
        if time.monotonic() - t > seconds:
            raise RuntimeError(what)
        time.sleep(0.25)


def main_wayland(py, out, w, h, home):
    """Unter Wayland messen: Weston ohne Bildschirm, TouchDeck wischt selbst."""
    runtime = os.path.join(out, "xdg")
    os.makedirs(runtime, exist_ok=True)
    os.chmod(runtime, 0o700)
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
    env["XDG_RUNTIME_DIR"] = runtime
    wlog = open(os.path.join(out, "weston.log"), "w", encoding="utf-8")  # noqa: SIM115
    comp = subprocess.Popen(["weston", "--backend=headless", f"--width={w}", f"--height={h}",
                             "--socket=touchdeck-wl", "--idle-time=0"], env=env, stdout=wlog, stderr=wlog)
    applog = open(os.path.join(out, "app.log"), "w", encoding="utf-8")  # noqa: SIM115
    app = None
    result = {"ok": False}
    try:
        wait_file(os.path.join(runtime, "touchdeck-wl"), comp, 20, "Weston startet nicht")
        app_env = dict(env, WAYLAND_DISPLAY="touchdeck-wl", QT_QPA_PLATFORM="wayland", TOUCHDECK_HOME=home,
                       TOUCHDECK_BENCH=out, TOUCHDECK_BENCH_SWIPES="1", QTWEBENGINE_DISABLE_SANDBOX="1")
        app_env.pop("QT_SCALE_FACTOR", None)
        app = subprocess.Popen([py, APP, "--fullscreen"], env=app_env, stdout=applog, stderr=subprocess.STDOUT)
        wait_file(os.path.join(out, "ready"), app, 120, "TouchDeck wurde nicht fertig (kein Videobild)")
        wait_file(os.path.join(out, "done"), app, 120, "TouchDeck hat nicht fertig gewischt")
        time.sleep(0.5)
        with open(os.path.join(out, "quit"), "w", encoding="utf-8") as f:
            f.write("1")
        try:
            app.wait(timeout=30)
        except subprocess.TimeoutExpired:
            app.kill()
        rows = read_log(os.path.join(out, "frames.log"))
        marks = [t for k, t, r in rows if k == "P"]
        info = next((json.loads(r) for k, _t, r in rows if k == "I"), {})
        result = analyse(rows, marks[0], marks[-1])
        result["geraet"] = info
        result["ende"] = next((json.loads(r) for k, _t, r in rows if k == "X"), {})
        video_ok = info.get("video") and result["video_beim_wischen_pro_s"] > 0
        result["ok"] = bool(result["ruckler"] == 0 and video_ok and result["wischer"] >= 12)
    except Exception as exc:  # noqa: BLE001
        result["fehler"] = f"{type(exc).__name__}: {exc}"
    finally:
        if app is not None and app.poll() is None:
            app.kill()
        comp.kill()
        applog.close()
        wlog.close()
    return result


def main():
    py, out = sys.argv[1], os.path.abspath(sys.argv[2])
    rest = [a for a in sys.argv[3:] if not a.startswith("--")]
    wayland = "--wayland" in sys.argv[3:]
    w, h = (int(x) for x in (rest[0] if rest else "1920x1080").split("x"))
    tag = os.path.basename(out)
    os.makedirs(out, exist_ok=True)
    home = os.path.join(out, "home")
    os.makedirs(os.path.join(home, "config"), exist_ok=True)
    with open(os.path.join(home, "config", "config.json"), "w", encoding="utf-8") as f:
        json.dump(demo_config(), f, ensure_ascii=False)
    for name in ("ready", "quit", "done", "frames.log"):
        if os.path.exists(os.path.join(out, name)):
            os.remove(os.path.join(out, name))
    if wayland:
        return report(main_wayland(py, out, w, h, home), out)

    env = dict(os.environ, DISPLAY=DISPLAY)
    xvfb = subprocess.Popen(["Xvfb", DISPLAY, "-screen", "0", f"{w}x{h}x24", "-nolisten", "tcp", "+extension", "RANDR"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    app_env = dict(env, TOUCHDECK_HOME=home, TOUCHDECK_BENCH=out, QTWEBENGINE_DISABLE_SANDBOX="1",
                   QT_QPA_PLATFORM="xcb")
    app_env.pop("QT_SCALE_FACTOR", None)
    applog = open(os.path.join(out, "app.log"), "w", encoding="utf-8")  # noqa: SIM115 – offen, solange die App läuft
    app = subprocess.Popen([py, APP, "--fullscreen"], env=app_env, stdout=applog, stderr=subprocess.STDOUT)
    result = {"ok": False}
    rec = None
    try:
        t_wait = time.monotonic()
        while not os.path.exists(os.path.join(out, "ready")):
            if app.poll() is not None:
                raise RuntimeError(f"TouchDeck hat sich beendet (Code {app.returncode})")
            if time.monotonic() - t_wait > 120:
                raise RuntimeError("TouchDeck wurde nicht fertig (kein Videobild nach 2 Minuten)")
            time.sleep(0.25)
        time.sleep(3.0)                                   # erst einmal nur das Video laufen lassen
        phases = {}
        # Runde 1: messen (ohne Aufnahme, damit die nichts verfälscht)
        t0 = time.monotonic()
        y = int(h * 0.86)                  # unterhalb des Lautstärkereglers der Startseite
        for _name, x0, x1, dur, hold, flick in plan(w):
            swipe(env, x0, x1, dur, hold, y=y, flick=flick)
            time.sleep(0.9)
        t1 = time.monotonic()
        phases["messen"] = [t0, t1]
        time.sleep(1.0)
        # Runde 2: aufnehmen (60 Bilder pro Sekunde, verkleinert)
        video_path = os.path.join(out, "aufnahme.mp4")
        rec = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "1",
                                "-framerate", "60", "-video_size", f"{w}x{h}", "-i", DISPLAY,
                                "-vf", "scale=1280:-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
                                "-pix_fmt", "yuv420p", "-movflags", "+faststart", video_path], env=env)
        time.sleep(1.5)
        for _name, x0, x1, dur, hold, flick in [plan(w)[i] for i in (0, 1, 4, 5, 8, 9, 6, 7)]:
            swipe(env, x0, x1, dur, hold, y=y, flick=flick)
            time.sleep(0.9)
        time.sleep(1.0)
        rec.send_signal(signal.SIGINT)
        rec.wait(timeout=30)
        rec = None
        # Ende
        with open(os.path.join(out, "quit"), "w", encoding="utf-8") as f:
            f.write("1")
        try:
            app.wait(timeout=30)
        except subprocess.TimeoutExpired:
            app.kill()
        rows = read_log(os.path.join(out, "frames.log"))
        info = next((json.loads(r) for k, _t, r in rows if k == "I"), {})
        final = next((json.loads(r) for k, _t, r in rows if k == "X"), {})
        result = analyse(rows, *phases["messen"])
        result["geraet"] = info
        result["ende"] = final
        video_ok = info.get("video") and result["video_beim_wischen_pro_s"] > 0
        result["ok"] = bool(result["ruckler"] == 0 and video_ok and result["wischer"] >= 12)
        if os.path.exists(video_path):
            emit_file(video_path, f"{tag}/aufnahme.mp4")
    except Exception as exc:  # noqa: BLE001
        result["fehler"] = f"{type(exc).__name__}: {exc}"
    finally:
        if rec is not None:
            rec.kill()
        if app.poll() is None:
            app.kill()
        xvfb.kill()
        applog.close()
    return report(result, out)


def report(result, out):
    with open(os.path.join(out, "bericht.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    for name, label in (("app.log", "TouchDeck"), ("weston.log", "Weston")):
        try:
            with open(os.path.join(out, name), encoding="utf-8", errors="replace") as f:
                tail = f.read()[-3000:]
            if tail.strip():
                print(f"--- Ausgabe von {label} ---\n" + tail)
        except OSError:
            pass
    if result.get("ok"):
        print(f"WISCHEN FLÜSSIG – keine Ruckler bei {result['wischer']} Wischern, "
              f"Video beim Wischen {result['video_beim_wischen_pro_s']} Bilder/s")
        return 0
    print("WISCHEN-TEST FEHLGESCHLAGEN")
    return 1


if __name__ == "__main__":
    sys.exit(main())
