"use strict";
const $ = (id) => document.getElementById(id);
const WINDOW_S = 5;

// ---------- state ----------
// Channel colours: a pin keeps one colour for the session, on the board, its part row and its trace.
const CH = ["#f2b33d", "#45c4dc", "#d97ac7", "#8acd70", "#9aa6f2", "#ee8b5c"];
let chanOf = {}, chanN = 0;
function chan(pin) { return chanOf[pin] ||= CH[chanN++ % CH.length]; }
function tint(hex, a) { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`; }
let S;
function fresh() {
  chanOf = {}; chanN = 0;
  return { hello: null, vt: 0, lag: 0, end: null, uart: [], events: [], pins: {}, pinHist: {}, pwm: {}, leds: {}, dac: {}, dacHist: {},
           displays: {}, lcds: {}, tfts: {}, inputs: {}, gpart: {}, gin: {}, gpin: {}, outputs: new Set(), released: new Set(), n: 0,
           probes: {}, analogPins: new Set(), follows: {} };
}
S = fresh();

// ---------- message application (shared by replay and live) ----------
const speedWin = [];   // [wall ms, vt] of the last ticks (live): how fast the device runs against the wall clock
function trackSpeed(vt) {
  const now = performance.now();
  if (speedWin.length && vt < speedWin[speedWin.length - 1][1]) speedWin.length = 0;   // a restart
  speedWin.push([now, vt]);
  while (speedWin.length > 2 && now - speedWin[0][0] > 5000) speedWin.shift();
}
function speedNow() {   // device seconds per wall second over the last 5 s; null until 2 s of ticks
  if (speedWin.length < 2) return null;
  const [w0, v0] = speedWin[0], [w1, v1] = speedWin[speedWin.length - 1];
  return w1 - w0 < 2000 || performance.now() - w1 > 2000 ? null : (v1 - v0) * 1000 / (w1 - w0);
}
function apply(m) {
  S.n++;
  if (m.t === "paused" || m.t === "resumed" || m.t === "woken" || m.t === "hello") speedWin.length = 0;   // a stop is not slowness
  if (m.vt !== undefined && m.t !== "pin" && m.t !== "dac") S.vt = Math.max(S.vt, m.vt);
  switch (m.t) {
    case "capture": showCapture(m); break;
    case "hello": for (const g of m.gpio_parts || []) chan(g.pin); for (const w of m.watch || []) chan(w); S.hello = m; for (const p of m.parts || []) { S.inputs[p.name] = { ...(p.values || {}) }; } buildParts(); buildBoard(); netBoxes(m); break;
    case "tick": S.vt = m.vt; S.lag = m.lag_s || 0; trackSpeed(m.vt); break;
    case "uart": S.uart.push(m); break;
    case "pin": S.outputs.add(m.pin); S.pins[m.pin] = m.level; (S.pinHist[m.pin] ||= []).push([m.vt, m.level]); delete S.pwm[m.pin]; break;
    case "pwm": S.outputs.add(m.pin); S.pwm[m.pin] = m; S.pins[m.pin] = m.level; (S.pinHist[m.pin] ||= []).push([m.vt, "pwm", m.duty_pct, m.hz]); break;
    case "ws2812": S.outputs.add(m.pin); S.leds[m.pin] = m.leds; break;
    case "dac": if (!(m.pin in S.dac)) probeOption(m.pin); S.dac[m.pin] = m.mv; (S.dacHist[m.pin] ||= []).push([m.vt, m.mv]); break;
    case "display": S.displays[m.part] = m; break;
    case "lcd": S.lcds[m.part] = m; break;
    case "tft": S.tfts[m.part] = m; break;
    case "fault": (S.faults ||= {})[m.part] = m.mode; S.events.push(m); syncFaults(); break;
    case "input": (S.inputs[m.part] ||= {})[m.input] = m.value; S.follows[`${m.part}.${m.input}`] = m.signal; if (!m.by) S.events.push(m); break;   // by: a scene sets it
    case "drive": if (!m.by) S.events.push(m); S.pins[m.pin] = m.level; (S.pinHist[m.pin] ||= []).push([m.vt, m.level]); break;
    case "probe": if (m.on) S.probes[m.pin] ??= null; else delete S.probes[m.pin]; break;
    case "meter": if (m.pin in S.probes) S.probes[m.pin] = m; break;
    case "analog": if (m.part) S.follows[m.part] = m.signal; S.analogPins.add(m.pin); probeOption(m.pin); S.events.push(m); break;
    case "supply": S.supply = m.volts; S.events.push(m); syncSupply(); break;
    case "power": Object.assign(S, { pwm: {}, leds: {}, pins: {}, dac: {}, gpart: {} }); S.events.push(m); break;   // outputs start again; the session sends what is still there
    case "update": if (m.state === "runs") S.version = m.version; S.events.push(m); break;
    case "paused": case "resumed": case "error": case "mqtt": case "ble": case "http": case "can": case "lora": case "note": case "modbus": case "gps": case "modem": S.events.push(m); break;
    case "battery": S.battery = m; break;
    case "memory": S.memory = m; memoryLine(); break;
    case "coverage": S.coverage = m; coverageShow(); break;
    case "part": S.gpart[m.name] = m.state; break;
    case "part_input": S.events.push(m); delete S.follows[m.name]; if (m.what === "turn" || m.what === "press" || m.what === "x" || m.what === "y") { const e = ((S.gpin ||= {})[m.name] ||= {}); if (m.what === "turn") e.turns = (e.turns || 0) + m.value; else e[m.what] = m.value; } else S.gin[m.name] = m.value; break;
    case "end": S.end = m; S.events.push(m); break;
  }
}

// ---------- parts ----------
function buildParts() {
  const parts = S.hello?.parts || [];
  $("partCount").textContent = parts.length ? `${parts.length}` : "";
  const box = $("parts"); box.innerHTML = "";
  if (!parts.length) return;   // the rack shows only bus parts (sensors); GPIO parts sit next to the board
  for (const p of parts) {
    const el = document.createElement("div"); el.className = "part";
    el.innerHTML = `<header><b>${esc(p.name)}</b><span class="model">${esc(p.model)}</span><span class="badge">${esc(p.bus || "")}</span></header>`;
    for (const [name, spec] of Object.entries(p.inputs || {})) {
      if (spec.type === "uid") { el.appendChild(cardRow(p.name, name, spec)); continue; }
      if (spec.type === "text") { el.appendChild(textRow(p.name, name, spec)); continue; }
      if (spec.type === "point") { el.appendChild(penRow(p.name, name)); continue; }
      if (spec.unit === "mask") { el.appendChild(maskRow(p.name, name, spec)); continue; }
      const [lo, hi] = spec.range || [0, 100];
      const step = (hi - lo) > 200 ? 1 : 0.1;
      const row = document.createElement("div"); row.className = "input";
      row.innerHTML = `<div class="row"><span>${esc(label(name))}</span><span class="val"><span data-v></span><small>${esc(spec.unit || "")}</small>${followButton(p.name, name)}</span></div>
        <input type="range" class="slider" min="${lo}" max="${hi}" step="${step}" aria-label="${esc(`${p.name} ${label(name)} ${spec.unit || ""}`.trim())}">`;
      const slider = row.querySelector("input"), out = row.querySelector("[data-v]");
      slider.dataset.part = p.name; slider.dataset.input = name;
      const v0 = S.inputs[p.name]?.[name];
      slider.value = v0 ?? (lo + hi) / 2; out.textContent = v0 === undefined ? "—" : fmt(v0);
      slider.addEventListener("input", () => { out.textContent = fmt(+slider.value); });
      slider.addEventListener("change", () => send({ t: "set", part: p.name, input: name, value: +slider.value }));
      slider.disabled = mode !== "live";
      followForm(row.querySelector(".follow"), slider, { part: p.name, input: name, lo, hi, unit: spec.unit || "", now: () => +slider.value,
        stop: () => send({ t: "set", part: p.name, input: name, value: +slider.value }) });
      el.appendChild(row);
    }
    const fault = /^(lp)?(i2c|spi)/.test(p.bus || "") && mode === "live" ? faultRow(p.name, !/i2c/.test(p.bus) ? "" : p.bus === "i2c" ? ["renode", "qemu"].includes(S.hello?.engine) && "both" : ({ renode: "both", qemu: "scl" })[S.hello?.engine]) : null;
    if (fault) el.appendChild(fault);
    const plain = !Object.keys(p.inputs || {}).length;   // nothing to set (a display shows itself above): one line
    if (plain && !p.fidelity) continue;
    if (plain) el.innerHTML = "";
    if (p.fidelity) {
      const f = document.createElement("details"); f.className = "fid";
      f.innerHTML = `<summary>${plain ? `<b>${esc(p.name)}</b> ${esc(p.model)}: what is simulated` : "What is simulated"}</summary><p><em>Modelled:</em> ${esc(p.fidelity.modelled || "")}</p>
        <p><em>Timing:</em> ${esc(p.fidelity.timing || "")}</p><p><em>Not modelled:</em> ${esc((p.fidelity.not_modelled || []).join(", "))}</p>`;
      if (plain && fault) f.appendChild(fault);
      el.appendChild(f);
    }
    box.appendChild(el);
  }
  syncFaults();
}
function faultRow(part, holds) {   // simora/faults.py: what the part's wires do; holds: "scl" or "both", the lines that the engine can show held
  const row = document.createElement("div"); row.className = "input faultrow";
  row.innerHTML = `<div class="row"><span>Wires</span><span class="seg" role="group" aria-label="${esc(part)} wires">` +
    [["none", "OK", "Plugged in"], ["unplugged", "Unplugged", "The cable is out: no answer, and the part loses its power"], ["noisy", "Noisy", "One wrong bit in every read"],
     ...(holds === "both" ? [["stuck", "Holds bus", "The part keeps SDA low, as after a reset in the middle of a read, until the app sends it nine clocks. Click again to repeat"]] : []),
     ...(holds ? [["stretching", "Holds clock", "The part keeps SCL low, as one that stretches the clock without an end"]] : [])]
      .map(([v, t, tip]) => `<button type="button" data-part="${esc(part)}" data-fault="${v}" title="${tip}">${t}</button>`).join("") + "</span></div>";
  for (const b of row.querySelectorAll("button")) b.onclick = () => send({ t: "fault", part, mode: b.dataset.fault });
  return row;
}
function syncFaults() {
  for (const b of document.querySelectorAll("[data-fault]")) {
    const on = (S.faults?.[b.dataset.part] || "none") === b.dataset.fault;
    b.classList.toggle("on", on); b.setAttribute("aria-pressed", on);
  }
}
function maskRow(part, name, spec) {   // the levels at an expander's pins (one bit each): a switch for every pin
  const row = document.createElement("div"), n = Math.round(Math.log2((spec.range?.[1] ?? 255) + 1)); row.className = "input mask";
  row.innerHTML = `<div class="row"><span>${esc(name.toUpperCase())}</span><span class="val"><small>${n < 8 ? "a switch for each bit" : "level at each pin"}</small></span></div>
    <div class="bits">${[...Array(n)].map((_, i) => `<button type="button" class="press" data-bit="${i}" aria-label="${esc(`${part} ${name} pin ${i}`)}">${i}</button>`).join("")}</div>`;
  const now = () => +(S.inputs[part]?.[name] ?? 0), btns = [...row.querySelectorAll("button")];
  row.show = () => { for (const [i, b] of btns.entries()) { const on = !!(now() >> i & 1); b.classList.toggle("down", on); b.setAttribute("aria-pressed", on); b.title = on ? "high (1)" : "low (0)"; b.disabled = mode !== "live" || !!S.end; } };
  for (const [i, b] of btns.entries()) { b.onclick = () => send({ t: "set", part, input: name, value: now() ^ (1 << i) }); }
  row.show(); return row;
}
function textRow(part, name, spec) {   // a text that arrives when it is sent: a radio's packet
  const row = document.createElement("div"); row.className = "input card";
  row.innerHTML = `<div class="row"><span>${esc(label(name))}</span></div>
    <div class="cardctl"><input type="text" class="cardUid sent" maxlength="${spec.max}" spellcheck="false" autocomplete="off" placeholder="text"
      aria-label="${esc(`${part} ${label(name)}`)}"><button type="button" class="btn">Send</button></div>`;
  const text = row.querySelector("input"), btn = row.querySelector("button"), go = () => { if (text.value) send({ t: "set", part, input: name, value: text.value }); };
  btn.addEventListener("click", go);
  text.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  text.disabled = btn.disabled = mode !== "live";
  return row;
}
function cardRow(part, name, spec) {   // a contactless card: its UID, put on the reader and taken away
  const row = document.createElement("div"); row.className = "input card";
  const digits = spec.bytes.map((n) => 2 * n), on = S.inputs[part]?.[name];
  row.innerHTML = `<div class="row"><span>${esc(label(name))}</span><span class="val" data-v></span></div>
    <div class="cardctl"><input type="text" class="cardUid" maxlength="29" spellcheck="false" autocomplete="off"
      aria-label="${esc(`${part} ${label(name)} UID, ${digits.join(" or ")} hex digits`)}"><button type="button" class="btn"></button></div>`;
  const uid = row.querySelector("input"), btn = row.querySelector("button");
  uid.dataset.part = part; uid.dataset.input = name;
  uid.value = on || "04A1B2C3";
  const ok = () => { const t = uid.value.replace(/[\s:-]/g, ""); return /^[0-9a-f]*$/i.test(t) && digits.includes(t.length) && !(t.length === 8 && t.startsWith("88")); };
  uid.addEventListener("input", () => { uid.setCustomValidity(ok() ? "" : `${digits.join(" or ")} hex digits`); syncCard(uid); });
  btn.addEventListener("click", () => { if (S.inputs[part]?.[name] || ok()) send({ t: "set", part, input: name, value: S.inputs[part]?.[name] ? "" : uid.value }); });
  syncCard(uid);
  return row;
}
function syncCard(uid) {
  const v = S.inputs[uid.dataset.part]?.[uid.dataset.input], row = uid.closest(".card"), btn = row.querySelector("button");
  if (v) uid.value = v;
  row.querySelector("[data-v]").textContent = v ? "on the reader" : "no card";
  btn.textContent = v ? "Take away" : "Put on";
  uid.disabled = !!v || mode !== "live" || !!S.end;
  btn.disabled = mode !== "live" || !!S.end || (!v && !uid.checkValidity());
}
// ---------- touch panel ----------
// The pen follows the pointer on the display (or on the pad in the parts rack), in percent of the screen. A click can be
// shorter than one slice of device time, so the pen stays down for at least 0.1 s of it before it lifts.
const PEN_MIN_S = 0.1;
const pen = { at: null, sent: "", since: 0, up: false };
function penPart() {   // the first part with a point input: [part, input]
  for (const p of S.hello?.parts || []) for (const [n, s] of Object.entries(p.inputs || {})) if (s.type === "point") return [p.name, n];
  return null;
}
function bindPen(el, part = null) {
  const target = () => part || penPart(), can = () => mode === "live" && !S.end && target();
  const at = (e) => { const r = el.getBoundingClientRect(), pc = (v, lo, size) => Math.min(100, Math.max(0, 100 * (v - lo) / size)).toFixed(1);
    return `${pc(e.clientX, r.left + el.clientLeft, el.clientWidth)},${pc(e.clientY, r.top + el.clientTop, el.clientHeight)}`; };
  el.draggable = false;
  el.addEventListener("pointerdown", (e) => {
    if (e.button || !can()) return;
    e.preventDefault(); el.setPointerCapture(e.pointerId);
    Object.assign(pen, { at: at(e), since: S.vt, up: false, target: target() }); syncPen();
  });
  el.addEventListener("pointermove", (e) => { if (pen.at && !pen.up && el.hasPointerCapture(e.pointerId)) { pen.at = at(e); dirty = true; } });
  for (const t of ["pointerup", "pointercancel"]) el.addEventListener(t, () => { if (pen.at) { pen.up = true; dirty = true; } });
}
function syncPen() {
  if (pen.at) {
    if (S.end || mode !== "live") { pen.at = null; pen.sent = ""; }
    else if (pen.up && pen.sent === pen.at && S.vt - pen.since >= PEN_MIN_S) { pen.at = null; pen.sent = ""; send({ t: "set", part: pen.target[0], input: pen.target[1], value: "" }); }
    else if (pen.sent !== pen.at) { pen.sent = pen.at; send({ t: "set", part: pen.target[0], input: pen.target[1], value: pen.at }); }
  }
  for (const img of document.querySelectorAll("img.tft")) img.classList.toggle("touch", mode === "live" && !S.end && !!penPart());
  for (const pad of document.querySelectorAll(".penpad")) {
    const v = S.inputs[pad.dataset.part]?.[pad.dataset.input], dot = pad.firstElementChild;
    dot.hidden = !v;
    if (v) { const [x, y] = v.split(","); dot.style.left = x + "%"; dot.style.top = y + "%"; }
    pad.closest(".input").querySelector("[data-v]").textContent = v ? v.replace(",", " %, ") + " %" : "not touched";
  }
}
function penRow(part, name) {
  const row = document.createElement("div"); row.className = "input";
  row.innerHTML = `<div class="row"><span>${esc(label(name))}</span><span class="val" data-v></span></div>
    <div class="penpad" title="Press here or on the display to touch the panel"><i hidden></i></div>`;
  const pad = row.querySelector(".penpad"); pad.dataset.part = part; pad.dataset.input = name;
  bindPen(pad, [part, name]);
  return row;
}
function syncSliders() {
  syncPen(); syncFollow();
  document.querySelectorAll("input.cardUid:not(.sent)").forEach(syncCard);
  document.querySelectorAll(".input.mask").forEach((r) => r.show());
  for (const s of document.querySelectorAll("input.slider")) {
    const v = S.inputs[s.dataset.part]?.[s.dataset.input];
    if (v !== undefined && document.activeElement !== s) {
      s.value = v; s.parentElement.querySelector("[data-v]").textContent = S.follows[`${s.dataset.part}.${s.dataset.input}`] ? "∿ " + fmt(v) : fmt(v);
    }
    s.disabled = mode !== "live" || !!S.end;
  }
}

