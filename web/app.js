/* TouchDeck – Einrichten im Browser.
   Zeigt die Seiten so, wie sie am Gerät aussehen. Kacheln mit der Maus oder dem Finger ziehen
   (am Handy kurz halten), antippen zum Bearbeiten. „Speichern“ schickt alles ans Gerät.
   Sicherheit: Texte kommen nur als Text in die Seite (textContent), nie als HTML. */
"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const HEX = /^#[0-9a-fA-F]{6}$/;
  const WALL_KIND = {"3d": "3D", photo: "Foto", anim: "bewegt", video: "▶ animiert", custom: "eigen", none: ""};
  const MOTION = [["off", "Aus"], ["soft", "Sanft (spart Strom)"], ["smooth", "Flüssig"]];
  const EFFECT = [["none", "Kein Effekt"], ["snow", "❄ Schnee"], ["stars", "✨ Sterne"], ["fireflies", "🟡 Glühwürmchen"]];
  const STYLE = [["glass", "Glas"], ["color", "Farbig"], ["dark", "Dunkel"]];
  const SIZE_NAMES = {"1x1": "1 × 1", "2x1": "2 × 1", "1x2": "1 × 2", "2x2": "2 × 2"};
  const RICH = new Set(["power", "mining", "fan", "proxmox", "disk", "printer", "claude"]);
  const AURORA = [["#22d3ee", .25, .30, .55, .9], ["#8b5cf6", .72, .22, .60, .7], ["#ec4899", .85, .85, .50, 1.3],
                  ["#10b981", .18, .88, .50, 1.1], ["#3b82f6", .50, .60, .45, .6]];

  let S = null;            // Zustand vom Gerät
  let M = null;            // Bearbeitungsstand
  let undoStack = [], pendingUndo = null, dirty = false, saving = false;
  let page = 0, home = false, sel = null, tab = "tile", imgTab = null;
  let pages = [], logoHits = [], logoQuery = "", logoTimer = 0, newCount = 0;
  let drag = null, fxTimer = 0;

  // ---------------------------------------------------------------- Hilfen
  function h(tag, opt, ...kids) {
    const e = document.createElement(tag);
    if (opt) {
      if (opt.cls) e.className = opt.cls;
      if (opt.text !== undefined) e.textContent = opt.text;
      if (opt.style) for (const [k, v] of Object.entries(opt.style)) e.style.setProperty(k, v);
      if (opt.attrs) for (const [k, v] of Object.entries(opt.attrs)) e.setAttribute(k, v);
      if (opt.on) for (const [k, v] of Object.entries(opt.on)) e.addEventListener(k, v);
      if (opt.title) e.title = opt.title;
    }
    for (const k of kids.flat()) {
      if (k === null || k === undefined || k === false) continue;
      e.append(k instanceof Node ? k : document.createTextNode(String(k)));
    }
    return e;
  }
  const color = (c) => (HEX.test(c || "") ? c : "#334155");
  const typeName = (t) => (S.type_names && S.type_names[t]) || t;

  async function api(path, body) {
    const init = {method: body === undefined ? "GET" : "POST", headers: {"X-TouchDeck": "1"}, credentials: "same-origin"};
    if (body instanceof Blob) {
      init.body = body;
      init.headers["Content-Type"] = body.type;
    } else if (body !== undefined) {
      init.body = JSON.stringify(body);
      init.headers["Content-Type"] = "application/json";
    }
    const r = await fetch(path, init);
    let j = {};
    try { j = await r.json(); } catch (e) { /* leer */ }
    if (r.status === 401 && path !== "/api/login") { showLogin(); throw new Error("login"); }
    if (!r.ok) throw new Error(j.error || ("Fehler " + r.status));
    return j;
  }

  function fromState(st) {
    const d = st.display || {};
    return {buttons: st.buttons.map((b) => Object.assign({}, b)), theme: Object.assign({}, st.theme),
            dashboard: Object.assign({}, st.dashboard), settings: JSON.parse(JSON.stringify(st.settings)),
            display: {screen: d.screen || "auto", scale: d.scale || 0, fullscreen: !!d.fullscreen}};
  }

  // Änderung mit Rückgängig (ganze Ansicht neu)
  function change(fn) {
    undoStack.push(JSON.stringify(M));
    if (undoStack.length > 80) undoStack.shift();
    pendingUndo = null;
    fn();
    setDirty();
    renderAll();
  }
  // Tippen in ein Feld: ein Rückgängig-Schritt pro Feld, nur die Vorschau neu (Fokus bleibt)
  function typing(fn) {
    if (pendingUndo) { undoStack.push(pendingUndo); pendingUndo = null; }
    fn();
    setDirty();
    renderStage();
    renderPages();
  }
  let toastTimer = 0;
  function setDirty() {
    dirty = true;
    $("status").textContent = "● Nicht gespeichert";
    $("save").disabled = false;
    $("undo").disabled = !undoStack.length;
  }
  // Meldung unten in der Mitte: Fehler bleiben stehen, „Gespeichert“ verschwindet nach ein paar Sekunden
  function status(text, kind) {
    const t = $("toast");
    clearTimeout(toastTimer);
    t.textContent = text;
    t.className = "toast" + (kind ? " " + kind : "");
    t.hidden = !text;
    if (kind === "good") toastTimer = setTimeout(() => { t.hidden = true; }, 4500);
  }

  // ---------------------------------------------------------------- Anordnung wie am Gerät
  function pack(btns) {
    const cols = S.device.cols, rows = S.device.rows, out = [];
    let used;
    const np = () => { out.push([]); used = Array.from({length: rows}, () => Array(cols).fill(false)); };
    const fits = (r, c, w, hh) => {
      if (r + hh > rows || c + w > cols) return false;
      for (let dr = 0; dr < hh; dr++) for (let dc = 0; dc < w; dc++) if (used[r + dr][c + dc]) return false;
      return true;
    };
    const place = (b, w, hh) => {
      for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
        if (fits(r, c, w, hh)) {
          for (let dr = 0; dr < hh; dr++) for (let dc = 0; dc < w; dc++) used[r + dr][c + dc] = true;
          out[out.length - 1].push({b, r, c, w, h: hh});
          return true;
        }
      }
      return false;
    };
    np();
    for (const b of btns) {
      if (b.newpage && out[out.length - 1].length) np();
      let [w, hh] = String(b.size || "1x1").toLowerCase().split("x").map((n) => parseInt(n, 10) || 1);
      w = Math.max(1, Math.min(w, cols));
      hh = Math.max(1, Math.min(hh, rows));
      if (!place(b, w, hh)) { np(); place(b, w, hh); }
    }
    return out;
  }
  function geometry() {
    const W = S.device.w, H = S.device.h, cols = S.device.cols, rows = S.device.rows;
    const gx = 8, gy = 54, gap = 10;
    const cw = (W - 16 - gap * (cols - 1)) / cols, ch = (H - gy - 28 - gap * (rows - 1)) / rows;
    return {W, H, cols, rows, gx, gy, gap, cw, ch};
  }

  // Verschieben – genau wie am Gerät (TileDragger._drop)
  function applyDrop(bid, target) {
    const btns = M.buttons, ids = btns.map((b) => b.id), by = Object.fromEntries(btns.map((b) => [b.id, b]));
    if (!ids.includes(bid)) return false;
    const flags = Object.fromEntries(ids.map((i) => [i, !!by[i].newpage]));
    const before = JSON.stringify(ids.map((i) => [i, flags[i]]));
    const old = ids.indexOf(bid), rest = ids.filter((i) => i !== bid);
    let pos;
    if (target.kind === "tile") {
      if (!rest.includes(target.id)) return false;
      pos = rest.indexOf(target.id) + (old < ids.indexOf(target.id) ? 1 : 0);
    } else if (target.kind === "newpage") {
      pos = rest.length;
    } else {
      const onPage = (pages[target.page] || []).map((x) => x.b.id).filter((i) => i !== bid && rest.includes(i));
      if (!onPage.length) return false;
      pos = Math.max(...onPage.map((i) => rest.indexOf(i))) + 1;
    }
    if (flags[bid]) {
      flags[bid] = false;
      if (old + 1 < ids.length) flags[ids[old + 1]] = true;
    }
    if (target.kind === "tile" && old > ids.indexOf(target.id) && flags[target.id]) {
      flags[target.id] = false;
      flags[bid] = true;
    }
    if (target.kind === "newpage") flags[bid] = true;
    const order = rest.slice(0, pos).concat([bid], rest.slice(pos));
    if (JSON.stringify(order.map((i) => [i, flags[i]])) === before) return false;
    change(() => {
      M.buttons = order.map((i) => { const b = by[i]; b.newpage = flags[i]; return b; });
    });
    return true;
  }

  // ---------------------------------------------------------------- Bilder
  function imgKey(b) {
    let img = b.image || "";
    if (img === "auto") img = S.type_images[b.type] || "";
    return img;
  }
  function logoUrl(slug) { return S.logo_base + "/png/" + slug + ".png"; }
  function imgNode(key, cls, fallbackEmoji) {
    if (!key) return h("div", {cls: "te", text: fallbackEmoji || "⭐"});
    const img = h("img", {cls, attrs: {alt: "", draggable: "false", loading: "lazy"}});
    const m = /^logo-([a-z0-9][a-z0-9-]*)\.png$/.exec(key);
    img.src = key.startsWith("logo:") ? logoUrl(key.slice(5)) : "/api/img?k=" + encodeURIComponent(key);
    img.addEventListener("error", () => {
      if (m && !img.dataset.cdn) { img.dataset.cdn = "1"; img.src = logoUrl(m[1]); return; }
      img.replaceWith(h("div", {cls: "te", text: fallbackEmoji || "⭐"}));
    }, {once: false});
    return img;
  }

  // ---------------------------------------------------------------- Vorschau des Geräts
  function tileNode(b, x, y, w, hh, small) {
    const st = b.type === "earnwatch" ? "earn" : (M.theme.wall === "none" ? "plain" : M.theme.tiles);
    const t = h("div", {cls: "tile " + st, style: {left: x + "px", top: y + "px", width: w + "px", height: hh + "px", "--c": color(b.color)},
                        attrs: {"data-id": b.id}});
    if (b.id === sel && !small) t.classList.add("sel");
    if (b.type === "earnwatch") {
      t.append(h("div", {cls: "tk", text: "EarnWatch", style: {color: "#2f4d0f"}}), imgNode("builtin:earnwatch", "ti", "📈"),
               h("div", {cls: "tn", text: b.name || "EarnWatch"}));
    } else if (b.live && b.live[0]) {
      t.append(h("div", {cls: "tb", text: b.live[0]}));
      if (b.live[1]) t.append(h("div", {cls: "ts", text: b.live[1]}));
    } else {
      t.append(imgNode(imgKey(b), "ti", b.icon), h("div", {cls: "tn", text: b.name || "(ohne Name)"}));
      if (RICH.has(b.type) && hh > 90) t.append(h("div", {cls: "ts", text: typeName(b.type)}));
    }
    if (b.locked) t.append(h("div", {cls: "lock", text: "🔒", title: "Befehl/Programm – nur am Gerät änderbar"}));
    return t;
  }

  function wallLayer(small) {
    const wall = h("div", {cls: "wall"});
    const name = M.theme.wall;
    if (name === "aurora") {
      const cv = h("canvas", {attrs: {width: "96", height: "58"}});
      drawAurora(cv, small ? 3.2 : performance.now() / 1000);
      wall.append(cv);
      if (!small) wall.dataset.aurora = "1";
    } else if (name !== "none") {
      wall.style.backgroundImage = `url("/api/wall?n=${encodeURIComponent(name)}${small ? "&t=1" : ""}")`;
    }
    return wall;
  }
  function shadeLayer() {
    const d = M.theme.wall === "none" ? 0 : (M.theme.dim || 0) / 100;
    return h("div", {cls: "shade", style: {background: `linear-gradient(180deg,rgba(2,4,10,.45),rgba(2,4,10,0) 26%,rgba(2,4,10,0) 64%,rgba(2,4,10,.5)),rgba(2,4,10,${d})`}});
  }
  function drawAurora(cv, t0) {
    const x = cv.getContext("2d"), t = t0 * 0.12;
    x.globalCompositeOperation = "source-over";
    x.fillStyle = "#060a1c";
    x.fillRect(0, 0, 96, 58);
    x.globalCompositeOperation = "lighter";
    for (const [col, bx, by, r, sp] of AURORA) {
      const cx = 96 * (bx + 0.12 * Math.sin(t * sp + bx * 7)), cy = 58 * (by + 0.14 * Math.cos(t * sp * 0.8 + by * 5));
      const g = x.createRadialGradient(cx, cy, 0, cx, cy, 96 * r);
      g.addColorStop(0, col + "cc");
      g.addColorStop(1, col + "00");
      x.fillStyle = g;
      x.fillRect(0, 0, 96, 58);
    }
    x.globalCompositeOperation = "source-over";
  }

  function screenNode(idx, small) {
    const G = geometry();
    const scr = h("div", {cls: "screen", style: {width: G.W + "px", height: G.H + "px"}});
    scr.append(wallLayer(small), shadeLayer());
    if (idx < 0) {           // Startseite
      homeMock(scr, G);
      scr.append(dots(0));
      return scr;
    }
    scr.append(h("div", {cls: "dhead"}, h("i"), "TouchDeck", h("span", {cls: "ck", text: new Date().toTimeString().slice(0, 5)})));
    for (const p of pages[idx] || []) {
      const x = G.gx + p.c * (G.cw + G.gap), y = G.gy + p.r * (G.ch + G.gap);
      const w = p.w * G.cw + (p.w - 1) * G.gap, hh = p.h * G.ch + (p.h - 1) * G.gap;
      scr.append(tileNode(p.b, x, y, w, hh, small));
    }
    if (!small) {            // erste freie Stelle: neue Kachel
      const used = new Set();
      for (const p of pages[idx] || []) for (let r = p.r; r < p.r + p.h; r++) for (let c = p.c; c < p.c + p.w; c++) used.add(r * G.cols + c);
      for (let i = 0; i < G.cols * G.rows; i++) {
        if (used.has(i)) continue;
        const r = Math.floor(i / G.cols), c = i % G.cols;
        const t = h("div", {cls: "tile new", style: {left: G.gx + c * (G.cw + G.gap) + "px", top: G.gy + r * (G.ch + G.gap) + "px", width: G.cw + "px", height: G.ch + "px"},
                            on: {click: () => addTile(idx)}},
                    h("div", {cls: "te", text: "＋", style: {"font-weight": "300"}}), h("div", {cls: "ts", text: "Neue Kachel"}));
        scr.append(t);
        break;
      }
    }
    if (!small && M.theme.wall !== "none" && M.theme.effect !== "none" && M.theme.motion !== "off") {
      scr.append(h("canvas", {cls: "fx", attrs: {width: String(G.W), height: String(G.H)}}));
    }
    scr.append(dots(idx + (M.dashboard.enabled ? 1 : 0)));
    return scr;
  }
  function dots(on) {
    const n = pages.length + (M.dashboard.enabled ? 1 : 0);
    return h("div", {cls: "ddots"}, Array.from({length: n}, (_, i) => h("i", {cls: i === on ? "on" : ""})));
  }
  function homeMock(scr, G) {
    const W = G.W, H = G.H, lw = Math.round(W * 0.43);
    const now = new Date();
    const days = ["Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag"];
    const months = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
    const big = Math.max(48, Math.min(Math.round(H * 0.24), Math.round(W * 0.13)));
    scr.append(h("div", {cls: "bigclock", text: now.toTimeString().slice(0, 5), style: {left: "12px", top: Math.round(H * 0.07) + "px", "font-size": big + "px"}}));
    scr.append(h("div", {text: `${days[now.getDay()]}, ${now.getDate()}. ${months[now.getMonth()]}`,
                         style: {position: "absolute", left: "16px", top: Math.round(H * 0.07 + big * 1.18) + "px", "font-size": "19px", "font-weight": "600"}}));
    const wy = Math.round(H * 0.07 + big * 1.18 + 32);
    scr.append(h("div", {cls: "card", style: {left: "12px", top: wy + "px", width: (lw - 12) + "px", height: "54px"}},
                 h("div", {text: "🌤 " + (M.dashboard.city || "Wetter"), style: {position: "absolute", left: "14px", top: "15px", "font-size": "16px", "font-weight": "700"}})));
    const cy = wy + 66, ch = Math.max(60, Math.round((H - cy - 30 - 10) / 2)), cw = Math.round((lw - 12 - 10) / 2);
    [["CPU", "#2dd4bf"], ["GPU", "#a3e635"], ["RAM", "#c084fc"], ["NETZWERK", "#fbbf24"]].forEach(([n, c], i) => {
      scr.append(h("div", {cls: "card", style: {left: 12 + (i % 2) * (cw + 10) + "px", top: cy + Math.floor(i / 2) * (ch + 10) + "px", width: cw + "px", height: ch + "px"}},
                   h("div", {cls: "lab", text: n, style: {color: c}})));
    });
    const rx = lw + 12, rw = W - rx - 12, mh = Math.round((H - 24 - 26 - 12) * 0.62);
    scr.append(h("div", {cls: "card", style: {left: rx + "px", top: "12px", width: rw + "px", height: mh + "px"}}, h("div", {cls: "lab", text: "MUSIK", style: {color: "#f472b6"}})));
    scr.append(h("div", {cls: "card", style: {left: rx + "px", top: 12 + mh + 12 + "px", width: rw + "px", height: (H - 26 - 12 - mh - 24) + "px"}},
                 h("div", {cls: "lab", text: "ARBEITSSPEICHER", style: {color: "#c4b5fd"}})));
  }

  function renderStage() {
    const stage = $("stage");
    stage.textContent = "";
    pages = pack(M.buttons);
    if (page >= pages.length) page = pages.length - 1;
    if (home && !M.dashboard.enabled) home = false;
    const G = geometry();
    const avail = Math.max(260, stage.clientWidth - 30);
    const k = Math.min(1.25, avail / G.W);
    const view = h("div", {cls: "view", style: {width: G.W * k + "px", height: G.H * k + "px"}});
    const scr = screenNode(home ? -1 : page, false);
    scr.style.transform = `scale(${k})`;
    view.append(scr);
    const bezel = h("div", {cls: "bezel", attrs: {id: "bezel"}}, view);
    stage.append(bezel);
    $("pagetitle").textContent = home ? "Startseite" : `Seite ${page + 1} von ${pages.length}`;
    $("addtile").hidden = home;
    $("draghint").textContent = home ? "So sieht die Startseite mit deinem Hintergrund aus – einstellen unter „Startseite“ und „Hintergrund“."
      : (matchMedia("(pointer: coarse)").matches ? "Kachel kurz halten und ziehen · antippen zum Bearbeiten"
        : "Kacheln mit der Maus ziehen · anklicken zum Bearbeiten · auf eine Seite unten ziehen, um sie dorthin zu verschieben");
    for (const t of scr.querySelectorAll(".tile[data-id]")) {
      const b = M.buttons.find((x) => x.id === t.dataset.id);
      if (b) t.addEventListener("pointerdown", (e) => tileDown(e, b, t));
    }
    startFx();
  }

  function renderPages() {
    const box = $("pages");
    box.textContent = "";
    const G = geometry(), k = 152 / G.W;
    const thumb = (label, idx, isHome) => {
      const th = h("div", {cls: "th", style: {width: G.W * k + "px", height: G.H * k + "px"}});
      const scr = screenNode(isHome ? -1 : idx, true);
      scr.style.transform = `scale(${k})`;
      th.append(scr);
      const on = isHome ? home : (!home && idx === page);
      const b = h("button", {cls: "pg" + (on ? " on" : ""), attrs: {"data-page": isHome ? "home" : String(idx), type: "button"},
                             on: {click: () => { home = isHome; if (!isHome) page = idx; if (isHome) tab = "home"; renderAll(); }}}, th, label);
      return b;
    };
    if (M.dashboard.enabled) box.append(thumb("Startseite", -1, true));
    pages.forEach((_, i) => box.append(thumb("Seite " + (i + 1), i, false)));
    box.append(h("button", {cls: "pg add", attrs: {"data-page": "new", type: "button"}, on: {click: () => addTile(-1)}},
                 h("div", {cls: "th", text: "＋", style: {width: G.W * k + "px", height: G.H * k + "px"}}), "Neue Seite"));
  }

  // kleine Bewegung in der Vorschau (Aurora, Schnee, Sterne, Glühwürmchen) – nur zur Ansicht
  function startFx() {
    clearInterval(fxTimer);
    const scr = $("stage").querySelector(".screen");
    if (!scr) return;
    const aur = scr.querySelector(".wall[data-aurora] canvas"), fx = scr.querySelector("canvas.fx");
    if (!aur && !fx) return;
    const parts = [], eff = M.theme.effect;
    let seed = 7;
    const rnd = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };
    const n = {snow: 70, stars: 80, fireflies: 22}[eff] || 0;
    for (let i = 0; i < n; i++) parts.push({x: rnd(), y: eff === "stars" ? rnd() * 0.75 : rnd(), r: eff === "snow" ? 1.2 + rnd() * 2 : eff === "stars" ? 0.8 + rnd() : 2 + rnd() * 1.4,
                                            vy: eff === "snow" ? 0.025 + rnd() * 0.045 : (rnd() - 0.5) * 0.03, vx: (rnd() - 0.5) * 0.025, ph: rnd() * 6.3, sp: 0.6 + rnd() * 1.2});
    let last = performance.now();
    const fps = M.theme.motion === "smooth" ? 12 : 6;
    fxTimer = setInterval(() => {
      if (!document.body.contains(scr)) { clearInterval(fxTimer); return; }
      const now = performance.now(), dt = Math.min(0.4, (now - last) / 1000), t = now / 1000;
      last = now;
      if (aur && M.theme.motion !== "off") drawAurora(aur, t);
      if (!fx) return;
      const x = fx.getContext("2d"), W = fx.width, H = fx.height;
      x.clearRect(0, 0, W, H);
      for (const p of parts) {
        if (eff === "snow") { p.y += p.vy * dt; p.x = (p.x + (p.vx * 0.5 + 0.01 * Math.sin(t * 0.8 + p.ph)) * dt + 1) % 1; if (p.y > 1.03) { p.y = -0.03; p.x = Math.random(); } }
        if (eff === "fireflies") { p.x = (p.x + (p.vx + 0.012 * Math.sin(t * 0.7 + p.ph)) * dt + 1) % 1; p.y = Math.min(1, Math.max(0.1, p.y + (p.vy + 0.01 * Math.cos(t * 0.5 + p.ph)) * dt)); }
        const a = eff === "stars" ? 0.3 + 0.7 * (0.5 + 0.5 * Math.sin(t * p.sp + p.ph)) : eff === "fireflies" ? 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * 1.3 + p.ph)) : 0.8;
        const rad = p.r * (eff === "snow" ? 1.6 : 3.5), cx = p.x * W, cy = p.y * H;
        const g = x.createRadialGradient(cx, cy, 0, cx, cy, rad);
        const col = eff === "fireflies" ? "214,255,120" : eff === "stars" ? "226,236,255" : "255,255,255";
        g.addColorStop(0, `rgba(${col},${a})`);
        g.addColorStop(Math.min(0.9, eff === "snow" ? 0.62 : 0.28), `rgba(${col},${a * 0.55})`);
        g.addColorStop(1, `rgba(${col},0)`);
        x.fillStyle = g;
        x.fillRect(cx - rad, cy - rad, rad * 2, rad * 2);
      }
    }, 1000 / fps);
  }

  // ---------------------------------------------------------------- Ziehen (Maus und Finger)
  function tileDown(e, b, el) {
    if (e.button !== undefined && e.button !== 0) return;
    if (drag) cancelDrag();
    drag = {id: b.id, el, x0: e.clientX, y0: e.clientY, started: false, touch: e.pointerType !== "mouse", target: null, timer: 0};
    if (drag.touch) drag.timer = setTimeout(() => { if (drag && !drag.started) startDrag(); }, 320);
    window.addEventListener("pointermove", tileMove, {passive: false});
    window.addEventListener("pointerup", tileUp);
    window.addEventListener("pointercancel", cancelDrag);
  }
  function startDrag() {
    const r = drag.el.getBoundingClientRect();
    const k = r.width / parseFloat(drag.el.style.width);
    const g = h("div", {cls: "dragghost", style: {width: r.width + "px", height: r.height + "px", left: r.left + "px", top: r.top + "px"}});
    const inner = drag.el.cloneNode(true);
    inner.classList.remove("sel");
    inner.style.left = "0px";
    inner.style.top = "0px";
    inner.style.transform = `scale(${k})`;
    inner.style.transformOrigin = "0 0";
    g.append(inner);
    document.body.append(g);
    drag.ghost = g;
    drag.offX = drag.x0 - r.left;
    drag.offY = drag.y0 - r.top;
    drag.started = true;
    drag.el.classList.add("dim");
    if (navigator.vibrate && drag.touch) { try { navigator.vibrate(12); } catch (err) { /* egal */ } }
  }
  function tileMove(e) {
    if (!drag) return;
    const dx = e.clientX - drag.x0, dy = e.clientY - drag.y0;
    if (!drag.started) {
      if (drag.touch) { if (Math.abs(dx) + Math.abs(dy) > 12) cancelDrag(); return; }
      if (Math.abs(dx) + Math.abs(dy) < 6) return;
      startDrag();
    }
    e.preventDefault();
    drag.ghost.style.left = e.clientX - drag.offX + "px";
    drag.ghost.style.top = e.clientY - drag.offY + "px";
    findTarget(e.clientX, e.clientY);
  }
  function clearMarks() {
    document.querySelectorAll(".tile.drop").forEach((x) => x.classList.remove("drop"));
    document.querySelectorAll(".pg.drop").forEach((x) => x.classList.remove("drop"));
    const bz = $("bezel");
    if (bz) bz.classList.remove("drop-end");
  }
  function findTarget(x, y) {
    clearMarks();
    drag.target = null;
    const under = document.elementFromPoint(x, y);
    if (!under) return;
    const pg = under.closest(".pg[data-page]");
    if (pg) {
      const v = pg.dataset.page;
      if (v === "home") return;
      drag.target = v === "new" ? {kind: "newpage"} : {kind: "end", page: parseInt(v, 10)};
      pg.classList.add("drop");
      return;
    }
    if (!under.closest("#stage .screen") || home) return;
    const t = under.closest(".tile[data-id]");
    if (t && t.dataset.id !== drag.id) {
      drag.target = {kind: "tile", id: t.dataset.id};
      t.classList.add("drop");
      return;
    }
    if (!t) {
      drag.target = {kind: "end", page};
      $("bezel").classList.add("drop-end");
    }
  }
  function tileUp() {
    if (!drag) return;
    const d = drag;
    endListeners();
    clearTimeout(d.timer);
    if (!d.started) {                   // kein Ziehen: antippen = auswählen
      drag = null;
      sel = d.id;
      tab = "tile";
      imgTab = null;
      renderAll();
      return;
    }
    clearMarks();
    if (d.ghost) d.ghost.remove();
    d.el.classList.remove("dim");
    drag = null;
    if (d.target) applyDrop(d.id, d.target);
  }
  function cancelDrag() {
    if (!drag) return;
    endListeners();
    clearTimeout(drag.timer);
    clearMarks();
    if (drag.ghost) drag.ghost.remove();
    if (drag.el) drag.el.classList.remove("dim");
    drag = null;
  }
  function endListeners() {
    window.removeEventListener("pointermove", tileMove);
    window.removeEventListener("pointerup", tileUp);
    window.removeEventListener("pointercancel", cancelDrag);
  }

  // ---------------------------------------------------------------- Kacheln anlegen
  function addTile(pageIdx) {
    const b = {id: "_n" + (++newCount), name: "Neue Kachel", type: "web", target: "", size: "1x1", color: S.colors[0], newpage: false,
               confirm: false, kiosk: false, icon: "⭐", image: "auto", locked: false, live: null};
    change(() => {
      if (pageIdx < 0) {                 // eigene neue Seite
        b.newpage = true;
        M.buttons.push(b);
      } else {
        const onPage = (pages[pageIdx] || []).map((x) => M.buttons.indexOf(x.b));
        const at = onPage.length ? Math.max(...onPage) + 1 : M.buttons.length;
        M.buttons.splice(at, 0, b);
      }
      sel = b.id;
      tab = "tile";
      imgTab = null;
      home = false;
    });
    pages = pack(M.buttons);
    const idx = pages.findIndex((pg) => pg.some((x) => x.b.id === b.id));
    if (idx >= 0 && idx !== page) { page = idx; renderAll(); }
    setTimeout(() => { const n = document.querySelector('.pane input[data-f="name"]'); if (n) { n.focus(); n.select(); } }, 30);
  }

  // ---------------------------------------------------------------- Seitenleiste
  function field(label, input) { return h("label", {cls: "f"}, label, input); }
  function input(value, opts, onInput) {
    const i = h("input", {cls: "in", attrs: opts || {}});
    i.value = value || "";
    i.addEventListener("focus", () => { pendingUndo = JSON.stringify(M); });
    i.addEventListener("input", () => typing(() => onInput(i.value)));
    return i;
  }
  function toggle(label, on, cb, hint, disabled) {
    const t = h("div", {cls: "tog" + (on ? " on" : "") + (disabled ? " dis" : ""), attrs: {role: "switch", "aria-checked": on ? "true" : "false", tabindex: "0"}},
                h("div", null, label, hint ? h("small", {text: hint}) : null), h("span", {cls: "sw2"}));
    if (!disabled) {
      const go = () => change(() => cb(!on));
      t.addEventListener("click", go);
      t.addEventListener("keydown", (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); go(); } });
    }
    return t;
  }
  function seg(options, value, cb, cls) {
    return h("div", {cls: cls || "seg"}, options.map(([k, label]) =>
      h("button", {cls: k === value ? "on" : "", text: label, attrs: {type: "button"}, on: {click: () => change(() => cb(k))}})));
  }

  function renderTabs() {
    const nav = $("tabs");
    nav.textContent = "";
    for (const [k, label] of [["tile", "🧩 Kachel"], ["bg", "🖼 Hintergrund"], ["home", "🏠 Startseite"], ["dev", "⚙ Gerät"]]) {
      nav.append(h("button", {cls: "tab" + (k === tab ? " on" : ""), text: label, attrs: {type: "button"},
                              on: {click: () => { tab = k; renderPanel(); renderTabs(); }}}));
    }
  }

  function renderPanel() {
    const pane = $("pane");
    pane.textContent = "";
    const build = {tile: panelTile, bg: panelBg, home: panelHome, dev: panelDev}[tab];
    pane.append(...build());
  }

  function panelTile() {
    const b = M.buttons.find((x) => x.id === sel);
    if (!b) {
      return [h("div", {cls: "empty"}, h("div", {cls: "ttl", text: "Kachel auswählen"}),
                h("div", {cls: "hint", text: "Tippe in der Vorschau auf eine Kachel, um Name, Ziel, Bild, Farbe und Größe zu ändern. Ziehen verschiebt sie – auch auf eine andere Seite."}),
                h("button", {cls: "btn", text: "＋ Neue Kachel", attrs: {type: "button"}, on: {click: () => addTile(home ? 0 : page)}}))];
    }
    const out = [];
    const pv = h("div", {cls: "pv"});
    pv.append(tileNode(Object.assign({}, b, {live: null}), 0, 0, 64, 64, true));
    const pgNo = pages.findIndex((pg) => pg.some((x) => x.b.id === b.id)) + 1;
    const ttl = h("div", {cls: "ttl", text: b.name || "(ohne Name)"});
    out.push(h("div", {cls: "tilehead"}, pv, h("div", {style: {"min-width": "0"}}, ttl,
                                                h("div", {cls: "meta", text: `${typeName(b.type)} · Seite ${pgNo} · ${SIZE_NAMES[b.size] || b.size}`}))));
    const name = input(b.name, {maxlength: "40", "data-f": "name", autocomplete: "off"}, (v) => { b.name = v; ttl.textContent = v || "(ohne Name)"; });
    out.push(field("Name", name));
    const typ = h("select", {cls: "in"});
    for (const [k, label] of S.types) typ.append(h("option", {text: label, attrs: {value: k}}));
    if (!S.types.some((x) => x[0] === b.type)) typ.append(h("option", {text: typeName(b.type), attrs: {value: b.type}}));
    typ.value = b.type;
    typ.disabled = !!b.locked;
    typ.addEventListener("change", () => change(() => {
      b.type = typ.value;
      if (S.no_target.includes(b.type)) b.target = "";
      if (b.image === "" || b.image === "auto" || !b.image) b.image = "auto";
    }));
    out.push(field("Typ", typ));
    const noTarget = S.no_target.includes(b.type);
    const tgt = input(noTarget ? "" : b.target, {maxlength: "500", placeholder: S.placeholders[b.type] || "", autocomplete: "off", spellcheck: "false"},
                      (v) => { b.target = v; });
    tgt.disabled = !!b.locked || noTarget;
    if (noTarget) tgt.placeholder = S.placeholders[b.type] || "– nicht nötig –";
    out.push(field(b.type === "web" ? "Adresse" : "Ziel", tgt));
    if (b.locked) out.push(h("div", {cls: "box", text: "🔒 Befehle und Programme lassen sich im Browser nur verschieben, umbenennen und umgestalten. Ändern geht am Gerät (⚙ → „Befehle und Programme auch im Browser ändern“)."}));
    if (/••••/.test(b.target || "")) out.push(h("div", {cls: "hint", text: "Der Schlüssel ist verdeckt und bleibt gespeichert. Zum Ändern die ganze Zeile neu eintragen."}));

    // Bild
    out.push(h("div", {cls: "sec", text: "Bild"}));
    const cur = b.image || "";
    if (!imgTab) imgTab = cur === "" ? "emoji" : cur === "auto" ? "auto" : cur.startsWith("builtin:") ? "sym" : (cur.startsWith("logo") ? "logo" : (S.own_images.includes(cur) ? "own" : "auto"));
    out.push(h("div", {cls: "chips"}, [["auto", "✨ Automatisch"], ["logo", "🔍 Logos"], ["sym", "Symbole"], ["own", "Eigene"], ["emoji", "Emoji"]].map(([k, label]) =>
      h("button", {cls: k === imgTab ? "on" : "", text: label, attrs: {type: "button"}, on: {click: () => { imgTab = k; if (k === "auto") change(() => { b.image = "auto"; }); else renderPanel(); }}}))));
    if (imgTab === "auto") {
      out.push(h("div", {cls: "hint", text: "TouchDeck sucht ein passendes Logo zum Namen oder zur Adresse (z. B. „Portainer“)."}));
    } else if (imgTab === "logo") {
      const q = h("input", {cls: "in", attrs: {placeholder: "Logo suchen, z. B. portainer, proxmox …", autocomplete: "off", spellcheck: "false"}});
      q.value = logoQuery;
      q.addEventListener("input", () => {
        logoQuery = q.value;
        clearTimeout(logoTimer);
        logoTimer = setTimeout(async () => {
          try { logoHits = (await api("/api/logos?q=" + encodeURIComponent(logoQuery))).names || []; } catch (e) { logoHits = []; }
          const grid = $("logogrid");
          if (grid) fillLogos(grid, b);
        }, 300);
      });
      out.push(q);
      const grid = h("div", {cls: "icons", attrs: {id: "logogrid"}});
      fillLogos(grid, b);
      out.push(grid);
      out.push(h("div", {cls: "hint", text: "Logos aus der Sammlung „dashboard-icons“. Das Gerät lädt das gewählte Logo beim Speichern."}));
    } else if (imgTab === "sym") {
      out.push(h("div", {cls: "icons"}, S.builtin.filter((n) => n !== "earnwatch").map((n) => {
        const k = "builtin:" + n;
        return h("button", {cls: cur === k ? "on" : "", attrs: {type: "button", title: n}, on: {click: () => change(() => { b.image = k; })}}, imgNode(k, "", "?"));
      })));
    } else if (imgTab === "own") {
      if (!S.own_images.length) out.push(h("div", {cls: "hint", text: "Noch keine eigenen Bilder. Lege PNG- oder SVG-Dateien im Ordner „icons“ der TouchDeck-Einstellungen ab."}));
      else out.push(h("div", {cls: "icons"}, S.own_images.map((n) => h("button", {cls: cur === n ? "on" : "", attrs: {type: "button", title: n}, on: {click: () => change(() => { b.image = n; })}}, imgNode(n, "", "?")))));
    } else {
      const em = input(b.icon, {maxlength: "16", placeholder: "Emoji, z. B. 🎮", autocomplete: "off"}, (v) => { b.icon = v; b.image = ""; });
      out.push(field("Emoji statt Bild", em));
    }

    // Farbe
    out.push(h("div", {cls: "sec", text: "Farbe"}));
    const sw = h("div", {cls: "sw"});
    for (const c of S.colors) sw.append(h("button", {cls: b.color === c ? "on" : "", attrs: {type: "button", title: c}, style: {background: c}, on: {click: () => change(() => { b.color = c; })}}));
    const ci = h("input", {attrs: {type: "color", title: "Eigene Farbe"}});
    ci.value = color(b.color);
    ci.addEventListener("focus", () => { pendingUndo = JSON.stringify(M); });
    ci.addEventListener("input", () => typing(() => { b.color = ci.value; }));
    sw.append(ci);
    out.push(sw);

    // Größe
    out.push(h("div", {cls: "sec", text: "Größe"}));
    out.push(h("div", {cls: "sizes"}, S.sizes.map((s) => {
      const [w, hh] = s.split("x").map(Number);
      return h("button", {cls: s === b.size ? "on" : "", attrs: {type: "button"}, on: {click: () => change(() => { b.size = s; })}},
               h("i", {style: {"grid-template-columns": `repeat(${w},10px)`}}, Array.from({length: w * hh}, () => h("b"))), SIZE_NAMES[s] || s);
    })));
    out.push(toggle("Beginnt eine neue Seite", !!b.newpage, (v) => { b.newpage = v; }));
    if (b.type === "cmd") out.push(toggle("Vor dem Ausführen nachfragen", !!b.confirm, (v) => { b.confirm = v; }, "", !!b.locked));
    if (b.type === "web" || b.type === "check") out.push(toggle("Vollbild (ohne Leiste oben)", !!b.kiosk, (v) => { b.kiosk = v; }));
    out.push(h("div", {cls: "row"},
      h("button", {cls: "btn", text: "⧉ Kopieren", attrs: {type: "button"}, on: {click: () => {
        if (b.locked) return;
        const c = Object.assign({}, b, {id: "_n" + (++newCount), name: (b.name + " 2").slice(0, 40), newpage: false, live: null});
        change(() => { M.buttons.splice(M.buttons.indexOf(b) + 1, 0, c); sel = c.id; });
      }}}),
      h("button", {cls: "btn red", text: "🗑 Löschen", attrs: {type: "button"}, on: {click: () => {
        if (!confirm(`„${b.name || "Kachel"}“ löschen?`)) return;
        change(() => { M.buttons.splice(M.buttons.indexOf(b), 1); sel = null; });
      }}})));
    if (b.locked) out[out.length - 1].firstChild.disabled = true;
    return out;
  }
  function fillLogos(grid, b) {
    grid.textContent = "";
    if (!logoQuery.trim()) { grid.append(h("div", {cls: "hint", text: "Suchbegriff eingeben."})); return; }
    if (!logoHits.length) { grid.append(h("div", {cls: "hint", text: "Nichts gefunden."})); return; }
    for (const slug of logoHits) {
      const key = "logo:" + slug;
      grid.append(h("button", {cls: b.image === key || b.image === `logo-${slug}.png` ? "on" : "", attrs: {type: "button", title: slug},
                               on: {click: () => change(() => { b.image = key; })}}, imgNode(key, "", "?")));
    }
  }

  function panelBg() {
    const t = M.theme, out = [];
    const anim = h("div", {cls: "walls"}), grid = h("div", {cls: "walls"});
    for (const w of S.walls) {
      const el = h("button", {cls: "w" + (w.name === t.wall ? " on" : "") + (w.kind === "anim" ? " aur" : ""), attrs: {type: "button", title: w.label},
                              on: {click: () => change(() => { t.wall = w.name; })}}, h("span", {text: w.label}));
      if (w.kind !== "anim" && w.kind !== "none") el.style.backgroundImage = `url("/api/wall?n=${encodeURIComponent(w.name)}&t=1")`;
      if (w.kind === "anim") el.append(h("em", {text: "▶ bewegt"}));
      if (w.kind === "custom") {
        el.append(h("button", {cls: "x", text: "✕", attrs: {type: "button", title: "Bild löschen"}, on: {click: (e) => { e.stopPropagation(); deleteWall(w.name); }}}));
      } else if (w.kind === "video") {
        el.append(h("em", {cls: "vid", text: S.video_ok ? "▶ animiert" : "Standbild",
                           attrs: {title: S.video_ok ? "Animierter Hintergrund aus EarnWatch – läuft auch beim Wischen weiter"
                                                     : "Dieses Gerät zeigt animierte Hintergründe als Standbild"}}));
      } else if (WALL_KIND[w.kind] && w.kind !== "anim") {
        el.append(h("em", {text: WALL_KIND[w.kind], style: {opacity: ".8"}}));
      }
      (w.kind === "video" ? anim : grid).append(el);
    }
    if (anim.childElementCount) out.push(h("div", {cls: "sec", text: "Animiert"}), anim);
    out.push(h("div", {cls: "sec", text: "Hintergrundbild"}));
    const file = h("input", {attrs: {type: "file", accept: "image/*", hidden: ""}});
    file.addEventListener("change", () => { if (file.files[0]) uploadWall(file.files[0]); file.value = ""; });
    grid.append(h("button", {cls: "w up", attrs: {type: "button"}, on: {click: () => file.click()}}, "⬆", h("span", {text: "Eigenes Bild", style: {position: "static", "text-shadow": "none"}})), file);
    out.push(grid);
    out.push(h("div", {cls: "sec", text: "Bewegung"}), seg(MOTION, t.motion, (v) => { t.motion = v; }));
    out.push(seg(EFFECT, t.effect, (v) => { t.effect = v; }));
    out.push(h("div", {cls: "hint", text: "Bewegung gibt es bei „Aurora“ und mit den Effekten. Sie läuft nur, wenn niemand den Bildschirm berührt, und pausiert beim Wischen und nachts. „Sanft“ spart Strom."}));
    out.push(h("div", {cls: "hint", text: S.video_ok
      ? "Die animierten Hintergründe (▶) laufen auch beim Wischen weiter – TouchDeck selbst hat dabei immer Vorrang. Pause nur nachts, im Ruhemodus und wenn eine andere Seite offen ist. Bei „Aus“ zeigen sie ihr Standbild."
      : "Animierte Hintergründe (▶) zeigen hier ihr Standbild – am Raspberry Pi wäre Video hinter den Kacheln zu langsam, sonst fehlt Qt Multimedia (install.sh noch einmal ausführen)."}));
    out.push(h("div", {cls: "sec", text: "Abdunkeln"}));
    const r = h("input", {attrs: {type: "range", min: "0", max: "80", step: "5"}});
    r.value = String(t.dim);
    r.addEventListener("pointerdown", () => { pendingUndo = JSON.stringify(M); });
    r.addEventListener("input", () => typing(() => { t.dim = parseInt(r.value, 10); }));
    out.push(r);
    out.push(h("div", {cls: "sec", text: "Kacheln"}), seg(STYLE, t.tiles, (v) => { t.tiles = v; }));
    out.push(toggle("Startseite auch mit Hintergrundbild", t.home_wall, (v) => { t.home_wall = v; }));
    out.push(toggle("Schrift „Inter“", t.font, (v) => { t.font = v; }, "Wenn die Schrift installiert ist (unter Linux macht das install.sh)."));
    return out;
  }

  function panelHome() {
    const d = M.dashboard;
    const out = [h("div", {cls: "sec", text: "Startseite"})];
    out.push(toggle("Startseite zeigen", d.enabled, (v) => { d.enabled = v; if (v) home = true; }, "Uhr, Wetter, Musik und die Werte des Geräts – vor den App-Seiten."));
    out.push(field("Ort für das Wetter", input(d.city, {maxlength: "60", placeholder: "z. B. Rostock", autocomplete: "off"}, (v) => { d.city = v; })));
    out.push(h("div", {cls: "hint", text: "Das Hintergrundbild stellst du unter „Hintergrund“ ein."}));
    return out;
  }

  function panelDev() {
    const s = M.settings, n = s.night, out = [];
    // Bildschirm: welcher, wie groß, Vollbild
    const info = S.display || {screens: [], current: "", auto: 1, used: 1, fixed: false};
    const D = M.display;
    out.push(h("div", {cls: "sec", text: "Bildschirm"}));
    const opts = [["auto", "Automatisch", "größter Bildschirm"]].concat(
      (info.screens || []).map((x) => [x.id, x.id, `${x.w} × ${x.h}` + (x.label ? " · " + x.label : "")]));
    out.push(h("div", {cls: "scrs"}, opts.map(([k, a, b]) =>
      h("button", {cls: "scr" + (k === D.screen ? " on" : ""), attrs: {type: "button"}, on: {click: () => change(() => { D.screen = k; })}},
        h("b", {text: a}), h("span", {text: b}), k === info.current ? h("i", {text: "● gerade hier"}) : null))));
    out.push(h("div", {cls: "hint", text: "Automatisch: Steckst du einen größeren Bildschirm an, zieht TouchDeck dorthin um. Ziehst du ihn ab, kommt es zurück."}));
    out.push(h("div", {cls: "sec", text: "Größe"}));
    if (info.fixed) {
      out.push(h("div", {cls: "box", text: `Fest eingestellt: ${Math.round((info.used || 1) * 100)} % (über QT_SCALE_FACTOR)`}));
    } else {
      out.push(seg([[0, `Automatisch · ${Math.round((info.auto || 1) * 100)} %`], [1, "100 %"], [1.25, "125 %"], [1.5, "150 %"], [1.75, "175 %"], [2, "200 %"]],
                   D.scale, (v) => { D.scale = v; }));
    }
    out.push(h("div", {cls: "hint", text: "Schrift und Kacheln wachsen mit dem Bildschirm mit. Ändern startet TouchDeck kurz neu."}));
    out.push(toggle("Vollbild beim Start", D.fullscreen, (v) => { D.fullscreen = v; }, "Ohne Fensterrahmen, füllt den ganzen Bildschirm."));
    if (s.brightness !== null && s.brightness !== undefined) {
      out.push(h("div", {cls: "sec", text: "Helligkeit"}));
      const r = h("input", {attrs: {type: "range", min: "5", max: "100", step: "5"}});
      r.value = String(s.brightness);
      const lab = h("span", {cls: "hint", text: s.brightness + " %"});
      r.addEventListener("pointerdown", () => { pendingUndo = JSON.stringify(M); });
      r.addEventListener("input", () => { lab.textContent = r.value + " %"; typing(() => { s.brightness = parseInt(r.value, 10); }); });
      out.push(h("div", {cls: "row"}, r, lab));
    }
    out.push(h("div", {cls: "sec", text: "Nachtmodus"}));
    out.push(toggle("Nachts automatisch", n.enabled, (v) => { n.enabled = v; }));
    const tm = (key, label) => {
      const i = h("input", {cls: "in", attrs: {type: "time", step: "300"}});
      i.value = n[key];
      i.addEventListener("change", () => { if (/^\d\d:\d\d$/.test(i.value)) change(() => { n[key] = i.value; }); });
      return h("label", {cls: "f"}, label, i);
    };
    out.push(h("div", {cls: "times"}, tm("start", "von"), tm("end", "bis")));
    out.push(seg([["off", "Bildschirm aus"], ["dim", "Nur dunkler"]], n.mode, (v) => { n.mode = v; }));
    if (n.mode === "dim") {
      const r = h("input", {attrs: {type: "range", min: "3", max: "80", step: "1"}});
      r.value = String(n.dim);
      r.addEventListener("pointerdown", () => { pendingUndo = JSON.stringify(M); });
      r.addEventListener("input", () => typing(() => { n.dim = parseInt(r.value, 10); }));
      out.push(field("Helligkeit nachts", r));
    }
    out.push(h("div", {cls: "sec", text: "Sicherheit"}));
    out.push(toggle("Einrichtung nur über Tailscale", s.tailscale_only, (v) => { s.tailscale_only = v; },
                    "Empfohlen: Im WLAN geht die PIN sonst unverschlüsselt durch die Luft. Danach erreichst du diese Seite nur noch über die Tailscale-Adresse."));
    out.push(h("div", {cls: "box"}, `TouchDeck ${S.version} · ${S.device.name}${S.platform ? " (" + S.platform + ")" : ""} · Raster ${S.device.cols} × ${S.device.rows}`,
               h("br"), S.commands ? "Befehle und Programme dürfen im Browser geändert werden." : "Befehle und Programme lassen sich im Browser nicht ändern (sicherer)."));
    return out;
  }

  // ---------------------------------------------------------------- Hintergrundbild hochladen
  async function uploadWall(f) {
    status("Bild wird vorbereitet …", "");
    try {
      const url = URL.createObjectURL(f);
      const img = await new Promise((ok, bad) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => bad(new Error("Bild lässt sich nicht lesen")); i.src = url; });
      const k = Math.min(1, 1600 / Math.max(img.naturalWidth, img.naturalHeight));
      const cv = h("canvas", {attrs: {width: String(Math.round(img.naturalWidth * k)), height: String(Math.round(img.naturalHeight * k))}});
      cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
      URL.revokeObjectURL(url);
      if (cv.width < 320 || cv.height < 200) throw new Error("Das Bild ist zu klein");
      const blob = await new Promise((ok) => cv.toBlob(ok, "image/jpeg", 0.88));
      status("Bild wird hochgeladen …", "");
      const r = await api("/api/wall", blob);
      S.walls = r.walls;
      change(() => { M.theme.wall = r.name; });
      status("Bild hochgeladen – noch speichern", "");
    } catch (e) {
      if (e.message !== "login") status("✗ " + e.message, "bad");
    }
  }
  async function deleteWall(name) {
    if (!confirm("Eigenes Bild löschen?")) return;
    try {
      const r = await api("/api/wall/delete", {name});
      S.walls = r.walls;
      if (M.theme.wall === name) change(() => { M.theme.wall = "band"; });
      else renderAll();
    } catch (e) {
      if (e.message !== "login") status("✗ " + e.message, "bad");
    }
  }

  // ---------------------------------------------------------------- Speichern
  async function save() {
    if (saving) return;
    saving = true;
    $("save").disabled = true;
    status("Speichere …", "");
    const payload = {
      buttons: M.buttons.map((b) => ({id: String(b.id).startsWith("_n") ? "" : b.id, name: b.name, type: b.type, target: b.target, size: b.size,
                                      color: b.color, newpage: !!b.newpage, confirm: !!b.confirm, kiosk: !!b.kiosk, image: b.image, icon: b.icon})),
      theme: M.theme, dashboard: M.dashboard, settings: M.settings, display: M.display,
    };
    try {
      const r = await api("/api/save", payload);
      const keep = sel && !String(sel).startsWith("_n") ? sel : null;
      S = r;
      M = fromState(S);
      sel = keep && M.buttons.some((b) => b.id === keep) ? keep : null;
      undoStack = [];
      dirty = false;
      renderAll();
      $("status").textContent = "";
      status("Gespeichert ✓ – das TouchDeck hat alles übernommen", "good");
      $("save").disabled = true;
    } catch (e) {
      if (e.message !== "login") { status("✗ " + e.message, "bad"); $("save").disabled = false; }
    } finally {
      saving = false;
    }
  }

  // ---------------------------------------------------------------- Ablauf
  function renderAll() {
    renderStage();
    renderPages();
    renderTabs();
    renderPanel();
    $("undo").disabled = !undoStack.length;
    $("save").disabled = !dirty || saving;
  }
  function showLogin() {
    $("app").hidden = true;
    $("login").hidden = false;
    $("pin").focus();
  }
  async function login() {
    $("lerr").textContent = "";
    try {
      await api("/api/login", {pin: $("pin").value});
      $("pin").value = "";
      await load();
    } catch (e) {
      $("lerr").textContent = e.message;
    }
  }
  async function load() {
    S = await api("/api/state");
    M = fromState(S);
    undoStack = [];
    dirty = false;
    $("devname").textContent = S.device.name;
    $("login").hidden = true;
    $("app").hidden = false;
    page = 0;
    home = false;
    renderAll();
    status("", "");
  }

  $("go").addEventListener("click", login);
  $("pin").addEventListener("keydown", (e) => { if (e.key === "Enter") login(); });
  $("save").addEventListener("click", save);
  $("undo").addEventListener("click", () => {
    if (!undoStack.length) return;
    M = JSON.parse(undoStack.pop());
    if (sel && !M.buttons.some((b) => b.id === sel)) sel = null;
    dirty = true;
    renderAll();
    $("status").textContent = "● Nicht gespeichert";
    status("", "");
  });
  $("addtile").addEventListener("click", () => addTile(home ? 0 : page));
  $("logout").addEventListener("click", async () => {
    if (dirty && !confirm("Nicht gespeicherte Änderungen verwerfen?")) return;
    try { await api("/api/logout", {}); } catch (e) { /* egal */ }
    dirty = false;
    showLogin();
  });
  window.addEventListener("resize", () => { if (M) { renderStage(); } });
  window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); if (dirty) save(); }
    if (e.key === "Escape" && drag) cancelDrag();
  });
  api("/api/state").then((st) => {
    S = st;
    M = fromState(S);
    $("devname").textContent = S.device.name;
    $("login").hidden = true;
    $("app").hidden = false;
    renderAll();
  }).catch(() => showLogin());
})();
