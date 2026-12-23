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
           probes: {}, analogPins: new Set() };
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
    case "input": (S.inputs[m.part] ||= {})[m.input] = m.value; if (!m.by) S.events.push(m); break;   // by: a scene sets it
    case "drive": S.events.push(m); S.pins[m.pin] = m.level; (S.pinHist[m.pin] ||= []).push([m.vt, m.level]); break;
    case "probe": if (m.on) S.probes[m.pin] ??= null; else delete S.probes[m.pin]; break;
    case "meter": if (m.pin in S.probes) S.probes[m.pin] = m; break;
    case "analog": S.analogPins.add(m.pin); probeOption(m.pin); S.events.push(m); break;
    case "paused": case "resumed": case "error": case "mqtt": case "ble": case "http": case "can": case "modbus": case "gps": case "modem": S.events.push(m); break;
    case "part": S.gpart[m.name] = m.state; break;
    case "part_input": S.events.push(m); if (m.what === "turn" || m.what === "press" || m.what === "x" || m.what === "y") { const e = ((S.gpin ||= {})[m.name] ||= {}); if (m.what === "turn") e.turns = (e.turns || 0) + m.value; else e[m.what] = m.value; } else S.gin[m.name] = m.value; break;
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
      const [lo, hi] = spec.range || [0, 100];
      const step = (hi - lo) > 200 ? 1 : 0.1;
      const row = document.createElement("div"); row.className = "input";
      row.innerHTML = `<div class="row"><span>${esc(label(name))}</span><span class="val"><span data-v></span><small>${esc(spec.unit || "")}</small></span></div>
        <input type="range" class="slider" min="${lo}" max="${hi}" step="${step}" aria-label="${esc(`${p.name} ${label(name)} ${spec.unit || ""}`.trim())}">`;
      const slider = row.querySelector("input"), out = row.querySelector("[data-v]");
      slider.dataset.part = p.name; slider.dataset.input = name;
      const v0 = S.inputs[p.name]?.[name];
      slider.value = v0 ?? (lo + hi) / 2; out.textContent = v0 === undefined ? "—" : fmt(v0);
      slider.addEventListener("input", () => { out.textContent = fmt(+slider.value); });
      slider.addEventListener("change", () => send({ t: "set", part: p.name, input: name, value: +slider.value }));
      slider.disabled = mode !== "live";
      el.appendChild(row);
    }
    if (p.fidelity) {
      const f = document.createElement("details"); f.className = "fid";
      f.innerHTML = `<summary>What is simulated</summary><p><em>Modelled:</em> ${esc(p.fidelity.modelled || "")}</p>
        <p><em>Timing:</em> ${esc(p.fidelity.timing || "")}</p><p><em>Not modelled:</em> ${esc((p.fidelity.not_modelled || []).join(", "))}</p>`;
      el.appendChild(f);
    }
    box.appendChild(el);
  }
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
function syncSliders() {
  document.querySelectorAll("input.cardUid").forEach(syncCard);
  for (const s of document.querySelectorAll("input.slider")) {
    const v = S.inputs[s.dataset.part]?.[s.dataset.input];
    if (v !== undefined && document.activeElement !== s) {
      s.value = v; s.parentElement.querySelector("[data-v]").textContent = fmt(v);
    }
    s.disabled = mode !== "live" || !!S.end;
  }
}

