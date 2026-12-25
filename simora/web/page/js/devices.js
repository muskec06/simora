// ---------- devices ----------
let devKey = "";
const chipMotors = () => (S.hello?.parts || []).filter(p => p.motor);   // a motor behind an I2C driver chip (drv8830)
const FAULT_BITS = [[0x10, "current limit"], [0x08, "too hot"], [0x04, "supply low"], [0x02, "short"]];
const motorWheel = n => `<svg class="motor" viewBox="-11 -11 22 22"><circle r="9" fill="#20262e" stroke="#38414d"/><g id="gpw-${esc(n)}" stroke="var(--accent)" stroke-width="2" stroke-linecap="round"><line x1="0" y1="0" x2="0" y2="-7.5"/><line x1="0" y1="0" x2="6.5" y2="3.75"/><line x1="0" y1="0" x2="-6.5" y2="3.75"/></g></svg>`;
const motorText = st => st.mode === "forward" || st.mode === "reverse" ? `${Math.abs(st.rpm).toFixed(0)} rpm ${st.mode === "forward" ? "fwd" : "rev"}` : Math.abs(st.rpm) >= 1 ? `${Math.abs(st.rpm).toFixed(0)} rpm ${st.mode}` : st.mode;
function buildDevices() {
  const keys = [...Object.keys(S.displays).map(k => "d:" + k), ...Object.keys(S.lcds).map(k => "c:" + k), ...Object.keys(S.tfts).map(k => "t:" + k), ...Object.keys(S.leds).map(k => "l:" + k), ...Object.keys(S.dac).map(k => "a:" + k), ...Object.keys(S.pwm).map(k => "p:" + k)];
  // buttons: watched pins the firmware has not driven (outputs send pin, pwm, ws2812 or dac messages)
  // (decided after 1.5 s of firmware time, so outputs have shown themselves; they are never driven)
  const gparts = S.hello?.gpio_parts || [], gpins = new Set(gparts.map(g => g.pin));
  // traced pins become press buttons only when the session declares no gpio parts (those carry their own controls)
  const inputs = mode === "live" && S.vt >= 1.5 && !gparts.length ? (S.hello?.watch || []).filter(p => !S.outputs.has(p)) : [];
  const key = keys.filter(k => !gpins.has(k.slice(2))).sort().join(",") + "|" + inputs.join(",") + "|" + gparts.map(g => g.name).join(",") + "|" + chipMotors().map(p => p.name).join(",") + "|" + Object.keys(S.probes).sort().join(",") + "|" + (S.hello || !bench.wiring ? "" : JSON.stringify(bench.wiring.wires));
  if (key === devKey) return; devKey = key;
  const box = $("devices"); box.innerHTML = "";
  if (inputs.length) {
    box.insertAdjacentHTML("beforeend", `<div class="device"><div class="dh"><b>Buttons</b> hold to press (pin low, released high)</div>
      <div class="controls">${inputs.map(p => `<button class="press" data-press="${esc(p)}">${esc(p.replace("GPIO", "IO"))}</button>`).join("")}</div></div>`);
    for (const b of box.querySelectorAll("[data-press]")) {
      if (!S.released.has(b.dataset.press)) { S.released.add(b.dataset.press); send({ t: "drive", pin: b.dataset.press, level: 1 }); }   // idle high (pull-up)
      const down = (e) => { e.preventDefault(); b.classList.add("down"); send({ t: "drive", pin: b.dataset.press, level: 0 }); };
      const up = () => { if (!b.classList.contains("down")) return; b.classList.remove("down"); send({ t: "drive", pin: b.dataset.press, level: 1 }); };
      b.addEventListener("pointerdown", down); b.addEventListener("pointerup", up); b.addEventListener("pointerleave", up);
    }
  }
  for (const p of chipMotors()) {
    box.insertAdjacentHTML("beforeend", `<div class="device chipmotor"><div class="dh"><b>${esc(p.name)}</b> motor on the ${esc(p.model.toUpperCase())}<span class="badge" id="gpv-${esc(p.name)}">coast</span></div>
      <div class="cm">${motorWheel(p.name)}<span id="cmi-${esc(p.name)}"></span></div></div>`);
    MOTOR[p.name] = { angle: 0, rpm: 0 };
    startMotors();
  }
  if (!keys.filter(k => !gpins.has(k.slice(2))).length) { if (!inputs.length && !gparts.length && !chipMotors().length) box.innerHTML = partsPlan(); else if (gparts.length) buildGpioParts(box, gparts); return; }
  for (const name of Object.keys(S.displays)) {
    const d = S.displays[name];
    box.insertAdjacentHTML("beforeend", `<div class="device"><div class="dh"><b>${esc(name)}</b> ${d.width}×${d.height} OLED<span class="badge" id="oledst-${esc(name)}">on</span></div>
      <div class="oled-frame"><canvas class="oled" id="oled-${esc(name)}" width="${d.width * 4}" height="${d.height * 4}"></canvas></div></div>`);
  }
  for (const name of Object.keys(S.tfts)) {
    const d = S.tfts[name];
    box.insertAdjacentHTML("beforeend", `<div class="device"><div class="dh"><b>${esc(name)}</b> ${d.width}×${d.height} TFT<span class="badge" id="tftst-${esc(name)}">on</span></div>
      <div class="tft-frame"><img class="tft" id="tft-${esc(name)}" width="${d.width}" height="${d.height}" alt="${esc(name)} screen"></div></div>`);
    bindPen($("tft-" + name));
  }
  for (const name of Object.keys(S.lcds)) {
    const cells = (r) => Array.from({ length: 16 }, (_, i) => `<span id="lcd-${esc(name)}-${r}-${i}"></span>`).join("");
    box.insertAdjacentHTML("beforeend", `<div class="device"><div class="dh"><b>${esc(name)}</b> 16×2 LCD<span class="badge" id="lcdst-${esc(name)}">on</span></div>
      <div class="lcd-frame"><div class="lcd" id="lcd-${esc(name)}"><div class="lr">${cells(0)}</div><div class="lr">${cells(1)}</div></div></div></div>`);
  }
  for (const pin of Object.keys(S.leds)) {
    box.insertAdjacentHTML("beforeend", `<div class="device"><div class="dh"><b>WS2812</b> strip on ${esc(pin)}<span class="badge">${S.leds[pin].length} LEDs</span></div>
      <div class="strip" id="strip-${esc(pin)}">${S.leds[pin].map(() => '<div class="led"></div>').join("")}</div></div>`);
  }
  if (gparts.length) buildGpioParts(box, gparts);
  const probes = Object.keys(S.probes);
  if (probes.length) {   // voltmeter (S3-09a): readings come from the session's meter messages
    box.insertAdjacentHTML("beforeend", `<div class="device"><div class="dh"><b>Voltmeter</b> mean · RMS · min–max per slice</div>${probes.map(p =>
      `<div class="vm" style="--ch:${chan(p)}"><span class="n">${esc(p.replace("GPIO", "IO"))}</span><span class="k" id="vk-${esc(p)}">—</span><span class="r" id="vr-${esc(p)}">waiting</span><button data-unprobe="${esc(p)}" aria-label="Remove the probe on ${esc(p)}" title="Remove">×</button></div>`).join("")}</div>`);
    box.querySelectorAll("[data-unprobe]").forEach(b => b.onclick = () => send({ t: "probe", pin: b.dataset.unprobe, on: false }));
  }
  const meters = [...Object.keys(S.dac).map(p => ["dac", p]), ...Object.keys(S.pwm).filter(p => !gpins.has(p)).map(p => ["pwm", p])];   // a part's own row shows its PWM
  if (meters.length) {
    box.insertAdjacentHTML("beforeend", `<div class="device"><div class="dh"><b>Outputs</b> DAC and PWM</div>${meters.map(([k, p]) =>
      `<div class="meter"><span class="n">${esc(p.replace("GPIO", "IO"))}</span><div class="bar"><i id="m-${k}-${esc(p)}"></i></div><span class="v" id="mv-${k}-${esc(p)}">—</span></div>`).join("")}</div>`);
  }
}
function partsPlan() {   // before a run: what is on the board and where, from the wiring
  const w = !S.hello && bench.wiring, power = /^(3V3|5V|GND|VBUS|VIN)$/;
  if (!w || !(w.bus.length + w.gpio.length)) return `<div class="empty">Displays, lights and controls of the parts appear here while the app runs.</div>`;
  const mods = Object.fromEntries((bench.catalog?.modules || []).map(m => [m.model, m.name]));
  const pins = n => [...new Set(w.wires.filter(x => x.part === n && !power.test(x.net)).map(x => `${x.pin} ${x.board.replace("GPIO", "IO")}`))].join(" · ");
  const row = (n, what, where) => `<div class="plan"><b>${esc(n)}</b><span>${esc(what)}</span>${where ? `<small>${esc(where)}</small>` : ""}</div>`;
  return `<div class="device"><div class="dh"><b>On this board</b> shown working after Build &amp; run</div>${w.bus.map(p => row(p.name, mods[p.model] || p.model, pins(p.name))).join("")}` +
    `${w.gpio.filter(g => SIMPLE[g.type]).map(g => row(g.name, SIMPLE[g.type] + (g.onboard ? " on the board" : ""), pins(g.name) || (g.pin || "").replace("GPIO", "IO"))).join("")}</div>`;
}
const GP_KIND = { led: "LED", relay: "relay", buzzer: "buzzer", servo: "servo", fan: "fan", fan4: "4-pin fan", button: "button", pir: "PIR", pot: "pot", ldr: "LDR", ntc: "NTC", motor: "DC motor", stepper: "stepper", tank: "tank", room: "room", joystick: "joystick", encoder: "encoder", sevenseg: "7-segment", shift595: "74HC595", tm1637: "TM1637", shift165: "74HC165", keypad: "keypad", sevenseg4: "4-digit 7-seg", amux16: "CD74HC4067", amux8: "74HC4051" };
const AMUX = {};    // analog multiplexer name -> channel volts, from its states
const MOTOR = {};   // name -> {angle, rpm, at}: the wheel turns between the session's states (they come at most 10 a second)
function motorFrame(now) {
  for (const [n, m] of Object.entries(MOTOR)) {
    if (m.at !== undefined) m.angle += m.rpm * 6 * (now - m.at) / 1000;   // rpm -> degrees per second
    m.at = now;
    const w = $("gpw-" + n); if (w) w.setAttribute("transform", `rotate(${m.angle % 360})`);
  }
  motorLoop = Object.keys(MOTOR).length > 0;
  if (motorLoop) requestAnimationFrame(motorFrame);
}
let motorLoop = false;   // one loop, however often the devices are built again
function startMotors() { if (!motorLoop) { motorLoop = true; requestAnimationFrame(motorFrame); } }
const canFollow = g => g.dir === "analog" && !String(g.pin).includes(".") && S.hello.engine !== "esp-emu";   // esp-emulator takes one voltage at a time
function buildGpioParts(box, gparts) {
  const where = g => g.pins ? `${g.params?.driver ? esc(g.params.driver.toUpperCase()) + " · " : ""}${Object.values(g.pins).map(p => esc(p.replace("GPIO", "IO"))).join(" ")}` : esc(g.pin.replace("GPIO", "IO"));
  const row = (g, icon, ctl) => `<div class="gp" data-gp="${esc(g.name)}" style="--ch:${chan(g.pin)}">${icon}<div><div class="n">${esc(g.name)}</div><div class="k">${GP_KIND[g.type]} · ${where(g)}</div></div><div>${ctl}</div><div class="v"><span id="gpv-${esc(g.name)}">—</span>${canFollow(g) ? followButton(g.name) : ""}</div></div>`;

  for (const k of Object.keys(MOTOR)) delete MOTOR[k];
  const html = gparts.map(g => {
    if (g.type === "fan" || g.type === "fan4") {   // four blades turning at the model's speed
      MOTOR[g.name] = { angle: 0, rpm: 0 };
      return row(g, `<svg class="motor" viewBox="-11 -11 22 22"><rect x="-10" y="-10" width="20" height="20" rx="3" fill="#20262e" stroke="#38414d"/><g id="gpw-${esc(g.name)}" fill="var(--accent)">${[0, 90, 180, 270].map(a => `<ellipse cx="0" cy="-4.6" rx="2.6" ry="4.4" transform="rotate(${a}) rotate(18)"/>`).join("")}</g><circle r="1.8" fill="#38414d"/></svg>`, "");
    }
    if (g.type === "motor") {   // a wheel with three spokes; the slider is the load on the shaft
      MOTOR[g.name] = { angle: 0, rpm: 0 };
      return row(g, `<svg class="motor" viewBox="-11 -11 22 22"><circle r="9" fill="#20262e" stroke="#38414d"/><g id="gpw-${esc(g.name)}" stroke="var(--accent)" stroke-width="2" stroke-linecap="round"><line x1="0" y1="0" x2="0" y2="-7.5"/><line x1="0" y1="0" x2="6.5" y2="3.75"/><line x1="0" y1="0" x2="-6.5" y2="3.75"/></g><circle r="1.6" fill="var(--accent)"/></svg>`,
        `<input type="range" min="0" max="100" value="0" title="load on the shaft" data-gpload="${esc(g.name)}">`);
    }
    if (g.type === "shift595" && g.params?.drives !== "sevenseg") {   // 74HC595: QA..QH as a row of 8 LEDs
      return row(g, `<svg class="motor" viewBox="0 0 22 22"><rect x="1" y="6" width="20" height="10" rx="2" fill="#20262e" stroke="#38414d"/>${[...Array(8)].map((_, k) =>
        `<circle id="gpb-${esc(g.name)}-${k}" cx="${3.2 + k * 2.2}" cy="11" r="0.95" fill="#3a434f"/>`).join("")}</svg>`, "");
    }
    if (g.type === "tm1637" || g.type === "sevenseg4") {   // the digits as text on a dark window, lit in the channel colour when on
      return row(g, `<svg class="motor" viewBox="0 0 22 22"><rect x="0.5" y="5" width="21" height="12" rx="2" fill="#20262e" stroke="#38414d"/><text id="gpd-${esc(g.name)}" x="11" y="14" text-anchor="middle" font-size="6.5" font-family="IBM Plex Mono, monospace" fill="#3a434f">8888</text></svg>`, "");
    }
    if (g.type === "sevenseg" || g.type === "shift595") {   // segments a..g and dp as bars, lit in the channel colour
      const S7 = { a: "M5 2h10", b: "M16 3v7", c: "M16 12v7", d: "M5 20h10", e: "M4 12v7", f: "M4 3v7", g: "M5 11h10" };
      return row(g, `<svg class="motor" viewBox="0 0 22 22">${Object.entries(S7).map(([s, d]) => `<path id="gps-${esc(g.name)}-${s}" d="${d}" stroke="#2a313b" stroke-width="2.4" stroke-linecap="round"/>`).join("")}<circle id="gps-${esc(g.name)}-dp" cx="19" cy="20" r="1.3" fill="#2a313b"/></svg>`, "");
    }
    if (g.type === "joystick") return row(g, '<span></span>', `<span class="joy"><input type="range" min="-100" max="100" value="0" title="X" data-gpaxis="${esc(g.name)}:x"><input type="range" min="-100" max="100" value="0" title="Y" data-gpaxis="${esc(g.name)}:y"><button class="press" data-gpsw="${esc(g.name)}">press</button></span>`);
    if (g.type === "keypad") {   // the keys as a grid; hold one to press it (simora/keypad.py)
      const rows = g.params?.layout === "4x3" ? ["123", "456", "789", "*0#"] : ["123A", "456B", "789C", "*0#D"];
      return row(g, '<span></span>', `<span class="joy" style="display:grid;grid-template-columns:repeat(${rows[0].length},auto);gap:2px">${rows.join("").split("").map(k => `<button class="press" data-gpkey="${esc(g.name)}:${esc(k)}" title="hold to press ${esc(k)}">${esc(k)}</button>`).join("")}</span>`);
    }
    if (g.type === "amux16" || g.type === "amux8") {   // a channel's voltage: pick the channel, set its volts (simora/amux.py)
      const n = g.type === "amux16" ? 16 : 8;
      return row(g, '<span></span>', `<span class="joy"><select data-gpamch="${esc(g.name)}" title="channel">${[...Array(n)].map((_, k) => `<option value="c${k}">${g.type === "amux16" ? "C" : "Y"}${k}</option>`).join("")}</select><input type="range" min="0" max="330" value="0" title="volts on the channel" data-gpamv="${esc(g.name)}"></span>`);
    }
    if (g.type === "shift165") return row(g, '<span></span>', `<span class="joy">${[..."abcdefgh"].map(c => `<button class="press" data-gp165="${esc(g.name)}:${c}" title="switch ${c.toUpperCase()}: closed reads 0">${c.toUpperCase()}</button>`).join("")}</span>`);
    if (g.type === "encoder") return row(g, '<span></span>', `<span class="joy"><button class="press" data-gpturn="${esc(g.name)}:-1" title="one detent counter-clockwise">⟲</button><button class="press" data-gpturn="${esc(g.name)}:1" title="one detent clockwise">⟳</button><button class="press" data-gpsw="${esc(g.name)}">press</button></span>`);
    if (g.type === "room") return row(g, `<svg class="motor" viewBox="0 0 22 22"><path d="M3 10 L11 3 L19 10 V19 H3 Z" fill="#20262e" stroke="#38414d"/><rect id="gph-${esc(g.name)}" x="6" y="15" width="4" height="3" rx="1" fill="#20262e" stroke="#38414d"/><circle id="gpf-${esc(g.name)}" cx="15" cy="15.5" r="2.2" fill="#20262e" stroke="#38414d"/></svg>`,
      `<input type="range" min="-10" max="40" value="${g.params?.ambient_c ?? 20}" title="outside temperature" data-gpamb="${esc(g.name)}">`);
    if (g.type === "tank") return row(g, `<svg class="motor" viewBox="0 0 22 22"><rect x="4" y="2" width="14" height="18" rx="2" fill="#20262e" stroke="#38414d"/><rect id="gpt-${esc(g.name)}" x="5" y="19" width="12" height="0" fill="#3b82f6" opacity=".8"/><circle id="gpp-${esc(g.name)}" cx="19.5" cy="3.5" r="2" fill="#20262e" stroke="#38414d"/></svg>`,
      `<input type="range" min="0" max="100" value="0" title="drain valve" data-gpload="${esc(g.name)}">`);
    if (g.type === "stepper") return row(g, `<svg class="motor" viewBox="-11 -11 22 22"><circle r="9" fill="#20262e" stroke="#38414d"/>${[0, 90, 180, 270].map(a => `<line x1="0" y1="-9" x2="0" y2="-7.5" stroke="#38414d" transform="rotate(${a})"/>`).join("")}<line id="gpa-${esc(g.name)}" x1="0" y1="0" x2="0" y2="-7.5" stroke="var(--accent)" stroke-width="2.2" stroke-linecap="round"/><circle r="1.6" fill="var(--accent)"/></svg>`, "");
    if (g.type === "servo") return row(g, `<svg class="servo" viewBox="-11 -11 22 22"><circle r="9" fill="#20262e" stroke="#38414d"/><line id="gpa-${esc(g.name)}" x1="0" y1="0" x2="0" y2="-8" stroke="var(--accent)" stroke-width="2.4" stroke-linecap="round"/></svg>`, "");
    if (g.dir === "out") return row(g, `<div class="gled ${g.type}" id="gpi-${esc(g.name)}"></div>`, "");
    if (g.type === "button") return row(g, '<span></span>', `<button class="press" data-gpbtn="${esc(g.name)}">hold</button>`);
    if (g.type === "pir") return row(g, '<span></span>', `<button class="press" data-gptog="${esc(g.name)}">motion</button>`);
    if (g.type === "pot") return row(g, '<span></span>', `<input type="range" min="0" max="100" value="50" data-gprange="${esc(g.name)}">`);
    if (g.type === "ntc") return row(g, '<span></span>', `<input type="range" min="-20" max="100" value="25" data-gpntc="${esc(g.name)}">`);
    return row(g, '<span></span>', `<input type="range" min="0" max="400" value="200" data-gplux="${esc(g.name)}">`);   // log10 lux x100: 1..10 000
  }).join("");
  box.insertAdjacentHTML("beforeend", `<div class="device${gparts.some(g => MULTI.includes(g.type)) ? " wide" : ""}"><div class="dh"><b>Parts</b> on GPIO pins<span class="badge">${gparts.length}</span></div>${html}</div>`);
  for (const c of box.querySelectorAll(".gp input, .gp select, .gp [data-gpbtn], .gp [data-gptog]"))   // a name for screen readers
    if (!c.hasAttribute("aria-label")) c.setAttribute("aria-label", [c.closest(".gp").dataset.gp, c.title || c.textContent.trim().slice(0, 12)].filter(Boolean).join(" "));
  const put = (name, value, text) => { send({ t: "part", name, value }); const v = $("gpv-" + name); if (v && text) v.textContent = text; };
  const hold = (b, down, up) => {   // held while the pointer, Space or Enter is down
    const on = (e) => { e.preventDefault(); if (b.classList.contains("down")) return; b.classList.add("down"); down(); };
    const off = () => { if (!b.classList.contains("down")) return; b.classList.remove("down"); up(); };
    const key = (e) => e.key === " " || e.key === "Enter";
    b.addEventListener("pointerdown", on); b.addEventListener("pointerup", off); b.addEventListener("pointerleave", off);
    b.addEventListener("keydown", (e) => { if (key(e) && !e.ctrlKey && !e.metaKey) on(e); }); b.addEventListener("keyup", (e) => { if (key(e)) off(); }); b.addEventListener("blur", off);
  };
  for (const b of box.querySelectorAll("[data-gpbtn]")) {
    const n = b.dataset.gpbtn, v = $("gpv-" + n); v.textContent = "released";
    hold(b, () => put(n, 1, "pressed"), () => put(n, 0, "released"));
  }
  for (const b of box.querySelectorAll("[data-gptog]")) {
    const n = b.dataset.gptog; $("gpv-" + n).textContent = "still";
    b.addEventListener("click", () => { const on = !b.classList.contains("down"); b.classList.toggle("down", on); put(n, on ? 1 : 0, on ? "motion" : "still"); });
  }
  for (const r of box.querySelectorAll("[data-gprange]")) {
    const n = r.dataset.gprange; $("gpv-" + n).textContent = "50 %";
    r.addEventListener("input", () => put(n, r.value / 100, r.value + " %"));
  }
  const say = (name, input, value) => send({ t: "part", name, input, value });
  for (const r of box.querySelectorAll("[data-gpaxis]")) {
    const [n, ax] = r.dataset.gpaxis.split(":");
    r.addEventListener("input", () => say(n, ax, r.value / 100));
    r.addEventListener("change", () => { r.value = 0; say(n, ax, 0); });   // a joystick springs back to the centre
  }
  for (const b of box.querySelectorAll("[data-gpkey]")) {   // a keypad key: held while the pointer is down
    const i = b.dataset.gpkey.indexOf(":"), n = b.dataset.gpkey.slice(0, i), k = b.dataset.gpkey.slice(i + 1);
    hold(b, () => say(n, k, 1), () => say(n, k, 0));
  }
  for (const r of box.querySelectorAll("[data-gpamv]")) {   // an analog multiplexer channel: volts on the picked channel
    const n = r.dataset.gpamv, ch = box.querySelector(`[data-gpamch="${CSS.escape(n)}"]`);
    r.addEventListener("input", () => say(n, ch.value, r.value / 100));
    ch.addEventListener("change", () => { r.value = Math.round((AMUX[n]?.[+ch.value.slice(1)] || 0) * 100); });
  }
  for (const b of box.querySelectorAll("[data-gp165]")) {   // a 74HC165 input: the switch toggles closed / open
    const [n, c] = b.dataset.gp165.split(":");
    b.addEventListener("click", () => { const on = !b.classList.contains("down"); b.classList.toggle("down", on); say(n, c, on ? 1 : 0); });
  }
  for (const b of box.querySelectorAll("[data-gpturn]")) {
    const [n, d] = b.dataset.gpturn.split(":"); b.addEventListener("click", () => say(n, "turn", +d));
  }
  for (const b of box.querySelectorAll("[data-gpsw]")) {
    const n = b.dataset.gpsw;
    hold(b, () => say(n, "press", 1), () => say(n, "press", 0));
  }
  for (const r of box.querySelectorAll("[data-gpamb]")) {
    const n = r.dataset.gpamb;
    r.addEventListener("input", () => send({ t: "part", name: n, value: +r.value }));
  }
  for (const r of box.querySelectorAll("[data-gpload]")) {
    const n = r.dataset.gpload;
    r.addEventListener("input", () => send({ t: "part", name: n, value: r.value / 100 }));
  }
  if (Object.keys(MOTOR).length) startMotors();
  for (const g of gparts.filter(canFollow)) {   // the volts at the part's pin follow a signal
    const el = box.querySelector(`[data-gp="${CSS.escape(g.name)}"]`);
    followForm(el.querySelector(".follow"), el, { part: g.name, lo: 0, hi: S.hello.vdd || 3.3, unit: "V at the pin", now: () => (S.hello.vdd || 3.3) / 2,
      stop: () => el.querySelector("input[type=range]").dispatchEvent(new Event("input")) });
  }
  for (const r of box.querySelectorAll("[data-gpntc]")) {
    const n = r.dataset.gpntc; $("gpv-" + n).textContent = "25 °C";
    r.addEventListener("input", () => put(n, +r.value, r.value + " °C"));
  }
  for (const r of box.querySelectorAll("[data-gplux]")) {
    const n = r.dataset.gplux, lux = () => Math.round(10 ** (r.value / 100)); $("gpv-" + n).textContent = "100 lx";
    r.addEventListener("input", () => put(n, lux(), lux() + " lx"));
  }
}
const GP_TEXT = { button: v => v ? "pressed" : "released", pir: v => v ? "motion" : "still", pot: v => Math.round(v * 100) + " %", ldr: v => Math.round(v) + " lx", ntc: v => Math.round(v) + " °C" };
function paintGpioParts() {
  for (const g of S.hello?.gpio_parts || []) {
    if (g.type === "joystick" || g.type === "encoder") { const v = $("gpv-" + g.name), e = S.gpin?.[g.name]; if (v && e) v.textContent = g.type === "encoder" ? `${e.turns || 0} detents` : `x ${(+e.x || 0).toFixed(2)} y ${(+e.y || 0).toFixed(2)}`; continue; }
    if (S.follows[g.name]) { $("gpv-" + g.name).textContent = "∿ " + S.follows[g.name]; continue; }
    if (g.dir !== "out" && S.gin[g.name] !== undefined && GP_TEXT[g.type]) {   // inputs show the value in effect (replays too)
      const v = $("gpv-" + g.name), x = S.gin[g.name]; if (v) v.textContent = GP_TEXT[g.type](x);
      const r = document.querySelector(`[data-gprange="${g.name}"],[data-gplux="${g.name}"],[data-gpntc="${g.name}"]`);
      if (r && document.activeElement !== r) r.value = g.type === "pot" ? Math.round(x * 100) : g.type === "ntc" ? Math.round(x) : Math.round(100 * Math.log10(Math.max(1, x)));
      const b = document.querySelector(`[data-gptog="${g.name}"]`); if (b) b.classList.toggle("down", !!x);
      continue;
    }
    const st = S.gpart[g.name]; if (!st || (g.dir !== "out" && !["amux16", "amux8", "keypad", "shift165"].includes(g.type))) continue;   // inputs that report a state
    const v = $("gpv-" + g.name);
    if (g.type === "fan" || g.type === "fan4") {
      if (MOTOR[g.name]) MOTOR[g.name].rpm = (st.rpm || 0) / 10;   // drawn at a tenth: 3000 rpm would strobe
      if (v) v.textContent = Math.abs(st.rpm) >= 1 ? `${Math.abs(st.rpm).toFixed(0)} rpm · ${st.drive_pct.toFixed(0)} %` : "stopped";
      continue;
    }
    if (g.type === "motor") {
      if (MOTOR[g.name]) MOTOR[g.name].rpm = st.rpm || 0;
      if (v) v.textContent = motorText(st);
      continue;
    }
    if (g.type === "shift595" && st.bits !== undefined && st.char === undefined) {   // the LED row: QA left
      const cc = chan(g.pin);
      for (let k = 0; k < 8; k++) { const el = $(`gpb-${g.name}-${k}`); if (el) el.setAttribute("fill", st.q >> k & 1 ? tint(cc, 1) : "#3a434f"); }
      if (v) v.textContent = st.bits;
      continue;
    }
    if ((g.type === "amux16" || g.type === "amux8") && st.volts !== undefined) {
      AMUX[g.name] = st.volts;
      const set = st.volts.map((x, k) => [k, x]).filter(([, x]) => x > 0);
      if (v) v.textContent = set.length ? set.slice(0, 3).map(([k, x]) => `${g.type === "amux16" ? "C" : "Y"}${k} ${x.toFixed(2)} V`).join(" · ") + (set.length > 3 ? " …" : "") : "all 0 V";
      continue;
    }
    if (g.type === "keypad" && st.held !== undefined) {
      if (v) v.textContent = st.held ? `held ${st.held}` : "no key";
      continue;
    }
    if (g.type === "shift165" && st.levels !== undefined) {
      if (v) v.textContent = st.closed ? `closed ${st.closed.toUpperCase()}` : "all open";
      continue;
    }
    if ((g.type === "tm1637" || g.type === "sevenseg4") && st.text !== undefined) {
      const on = st.on ?? true;
      const el = $("gpd-" + g.name); if (el) { el.textContent = st.text.replace(/ /g, "\u2007") || "\u2007"; el.setAttribute("fill", on ? tint(chan(g.pin), 1) : "#3a434f"); }
      if (v) v.textContent = !on ? "off" : g.type === "tm1637" ? `"${st.text}" · ${st.duty}` : `"${st.text}"${st.refresh_hz ? ` · ${st.refresh_hz} Hz` : ""}`;
      continue;
    }
    if (g.type === "sevenseg" || g.type === "shift595") {
      const cc = chan(g.pin);
      for (const s of "abcdefg") { const el = $(`gps-${g.name}-${s}`); if (el) el.setAttribute("stroke", st.segments.includes(s) ? tint(cc, 1) : "#2a313b"); }
      const dp = $(`gps-${g.name}-dp`); if (dp) dp.setAttribute("fill", st.dp ? tint(cc, 1) : "#2a313b");
      if (v) v.textContent = st.char === " " ? "blank" : `"${st.char}"${st.dp ? "." : ""}`;
      continue;
    }
    if (g.type === "room") {   // the heater glows, the fan lights; the reading goes to the sensor part
      const h = $("gph-" + g.name), f = $("gpf-" + g.name);
      if (h) h.setAttribute("fill", st.heater > 0 ? "#f97316" : "#20262e");
      if (f) f.setAttribute("fill", st.fan > 0 ? "#38bdf8" : "#20262e");
      if (v) v.textContent = `${st.temperature_c.toFixed(1)} °C · out ${st.ambient_c.toFixed(0)} °C${st.heater ? " · heat" : ""}${st.fan ? " · fan" : ""}`;
      continue;
    }
    if (g.type === "tank") {   // water up to the level; the dot is the pump
      const w = $("gpt-" + g.name), h = 16 * st.level_pct / 100; if (w) { w.setAttribute("y", 19 - h); w.setAttribute("height", h); }
      const pp = $("gpp-" + g.name); if (pp) pp.setAttribute("fill", st.pump > 0 ? "#34d399" : "#20262e");
      if (v) { v.textContent = `${st.level_pct.toFixed(1)} % · pump ${st.pump > 0 ? (st.pump < 1 ? Math.round(st.pump * 100) + " %" : "on") : "off"}${st.overflow_s ? " · overflow" : ""}`; v.style.color = st.overflow_s || st.dry_s ? "var(--warn, #f59e0b)" : ""; }
      continue;
    }
    if (g.type === "stepper") {   // the shaft where the counted steps put it; lost steps in warning colour
      const a = $("gpa-" + g.name); if (a) a.setAttribute("transform", `rotate(${st.angle})`);
      if (v) { v.textContent = `${st.angle.toFixed(1)}° · ${st.turns} turns${st.rpm ? ` · ${Math.abs(st.rpm).toFixed(1)} rpm` : ""}${st.lost ? ` · ${st.lost} lost` : ""}`; v.style.color = st.lost ? "var(--warn, #f59e0b)" : ""; }
      continue;
    }
    if (g.type === "servo") { const a = $("gpa-" + g.name); if (a && st.angle !== undefined) a.setAttribute("transform", `rotate(${st.angle})`); if (v) v.textContent = st.angle !== undefined ? st.angle.toFixed(0) + "°" : "—"; continue; }
    const i = $("gpi-" + g.name); if (!i) continue;
    const k = st.on ? (st.brightness_pct ?? 100) / 100 : 0, cc = chan(g.pin);   // lit in its channel colour
    i.style.background = k ? tint(cc, .25 + .75 * k) : "#20262e";
    i.style.boxShadow = k ? `0 0 ${4 + 10 * k}px ${2 * k}px ${tint(cc, .55)}` : "none";
    if (v) v.textContent = !st.on ? "off" : g.type === "buzzer" ? `${fmt(st.hz)} Hz` : st.brightness_pct !== undefined && st.brightness_pct < 100 ? st.brightness_pct.toFixed(0) + " %" : "on";
  }
}
function paintLcds() {
  for (const [name, d] of Object.entries(S.lcds)) {
    const panel = $("lcd-" + name); if (!panel) continue;
    panel.classList.toggle("dark", !d.backlight);
    const st = $("lcdst-" + name); if (st) st.textContent = !d.on ? "off" : d.backlight ? "on" : "no backlight";
    for (let r = 0; r < 2; r++) for (let i = 0; i < 16; i++) {
      const c = $(`lcd-${name}-${r}-${i}`); if (!c) continue;
      const ch = d.on ? (d.rows[r] || "")[i] || " " : " ";
      c.textContent = ch === " " ? "\u00a0" : ch;
      c.classList.toggle("cur", !!(d.on && d.cursor && d.cursor[0] === (r === 1) && d.cursor[1] === i));
    }
  }
}
function paintChipMotors() {
  for (const p of chipMotors()) {
    const st = S.gpart[p.name], v = $("gpv-" + p.name); if (!st || !v) continue;
    if (MOTOR[p.name]) MOTOR[p.name].rpm = st.rpm || 0;
    v.textContent = motorText(st);
    const f = FAULT_BITS.filter(([b]) => st.fault & b).map(([, t]) => t), i = $("cmi-" + p.name);
    i.textContent = `${Math.abs(st.amps).toFixed(2)} A` + (f.length ? ` · fault: ${f.join(", ")}` : ""); i.classList.toggle("bad", !!f.length);
  }
}
function paintTfts() {
  for (const [name, d] of Object.entries(S.tfts)) {
    const img = $("tft-" + name); if (!img || img._png === d.png) continue;
    img._png = d.png; img.src = "data:image/png;base64," + d.png;
    const st = $("tftst-" + name); if (st) st.textContent = d.on ? "on" : "off";
  }
}
function paintDevices() {
  paintGpioParts();
  paintLcds();
  paintTfts();
  paintChipMotors();
  for (const [name, d] of Object.entries(S.displays)) {
    const c = $("oled-" + name); if (!c) continue;
    const st = $("oledst-" + name); if (st) st.textContent = d.on ? "on" : "off";
    if (c._drawn === d) continue; c._drawn = d;   // a rebuilt device card has a fresh canvas
    const ctx = c.getContext("2d"), raw = atob(d.rows), stride = Math.ceil(d.width / 8), z = 4;
    ctx.fillStyle = "#04060a"; ctx.fillRect(0, 0, c.width, c.height);
    ctx.shadowColor = "rgba(120, 210, 255, .55)"; ctx.shadowBlur = 6; ctx.fillStyle = "#d7f3ff";
    for (let y = 0; y < d.height; y++) for (let x = 0; x < d.width; x++) {
      if (raw.charCodeAt(y * stride + (x >> 3)) >> (7 - (x & 7)) & 1) ctx.fillRect(x * z, y * z, z, z);
    }
    ctx.shadowBlur = 0;
  }
  for (const [pin, leds] of Object.entries(S.leds)) {
    const box = $("strip-" + pin); if (!box) continue;
    leds.forEach((c, i) => { const el = box.children[i]; if (!el) return; const off = c === "#000000";
      el.style.background = off ? "#20262e" : c; el.style.boxShadow = off ? "none" : `0 0 14px 3px ${c}99, inset 0 0 6px #ffffff66`; });
  }
  for (const [pin, mv] of Object.entries(S.dac)) {
    const b = $("m-dac-" + pin), v = $("mv-dac-" + pin); if (b) b.style.width = Math.min(100, mv / 33) + "%"; if (v) v.textContent = mv + " mV";
  }
  for (const [pin, p] of Object.entries(S.pwm)) {
    const b = $("m-pwm-" + pin), v = $("mv-pwm-" + pin); if (b) b.style.width = p.duty_pct + "%"; if (v) v.textContent = p.duty_pct.toFixed(1) + " %";
  }
  for (const [pin, m] of Object.entries(S.probes)) {
    const k = $("vk-" + pin), r = $("vr-" + pin); if (!k || !r) continue;
    if (!m) continue;
    if (!m.kind) { k.textContent = "—"; r.textContent = "no signal yet"; continue; }
    k.textContent = { adc: "ADC in", dac: "DAC", pwm: "PWM", digital: "digital" }[m.kind];
    const f = m.hz ? (m.hz >= 1000 ? (m.hz / 1000).toFixed(3) + " kHz" : m.hz.toFixed(1) + " Hz") : "";
    r.innerHTML = `<b>${m.mean_v.toFixed(3)} V</b><span>RMS ${m.rms_v.toFixed(3)}</span><span>${m.min_v.toFixed(2)}–${m.max_v.toFixed(2)} V</span>` +
      (m.kind === "pwm" ? `<span>${f} ${m.duty_pct.toFixed(1)} %</span>` : "");
  }
}

