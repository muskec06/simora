// ---------- console ----------
let uartShown = 0, evShown = 0;
// A user's own firmware (bench.catalog.own) prints as it likes, with ESP-IDF's colours; its server names the lines of the start.
const ANSI = /\x1b\[[0-9;]*m/g;
const ownBoot = () => { const o = typeof bench !== "undefined" && bench.catalog?.own; return o ? (o.bootRe ||= new RegExp(o.boot)) : null; };
function lineClass(s) { if (ownBoot()) return /^E \(|error|panic|abort/i.test(s) ? "E" : /^W \(/.test(s) ? "W" : isBoot(s) ? "boot" : "I";
  if (/^\[E\]|error|panic|abort/i.test(s)) return "E"; if (/^\[W\]/.test(s)) return "W"; if (/^\[I\]/.test(s)) return "I"; return "boot"; }
function isBoot(s) { const own = ownBoot(); return own ? own.test(s) : !/^\[[IWE]\]/.test(s); }
function renderConsole(reset) {
  const box = $("console"), q = $("filter").value.toLowerCase(), boot = $("showBoot").checked;
  if (reset) { box.innerHTML = ""; uartShown = 0; }
  const frag = document.createDocumentFragment();
  for (; uartShown < S.uart.length; uartShown++) {
    const m = S.uart[uartShown], line = m.line.replace(ANSI, "");
    if (!boot && isBoot(line)) continue;
    if (q && !line.toLowerCase().includes(q)) continue;
    const d = document.createElement("div"); d.className = "ln";
    d.innerHTML = `<span class="t">${m.vt.toFixed(2)}</span><span class="${lineClass(line)}">${esc(line)}</span>`;
    frag.appendChild(d);
  }
  box.appendChild(frag);
  const n = box.childElementCount, hid = S.uart.length - n;
  $("uartCount").textContent = `${n} line${n === 1 ? "" : "s"}`; $("uartCount").title = hid ? `${hid} more: boot log or filtered` : "";
  if ($("follow").checked) box.scrollTop = box.scrollHeight;
}
const gpartType = n => (S.hello?.gpio_parts || []).find(g => g.name === n)?.type;
function renderEvents(reset) {
  const box = $("events"); if (reset) { box.innerHTML = ""; evShown = 0; }
  for (; evShown < S.events.length; evShown++) {
    const m = S.events[evShown]; let txt = "", cls = "ev";
    if (m.t === "fault") txt = `${m.part}: ${m.mode === "none" ? "plugged in, quiet" : m.mode === "stuck" ? "holds the I2C bus" : m.mode === "stretching" ? "holds the I2C clock" : m.mode}`;
    else if (m.signal) txt = `${m.t === "input" ? m.part + "." + m.input : m.part || m.pin} follows ${m.signal}`;
    else if (m.t === "input") txt = `set ${m.part}.${m.input} = ${typeof m.value === "string" ? m.value || "none" : fmt(m.value)}`;
    else if (m.t === "drive") txt = `you → ${m.pin} ${m.level ? "high" : "low"}`;
    else if (m.t === "analog") txt = `analog ${m.pin} = ${m.volts} V`;
    else if (m.t === "part_input" && m.drive !== undefined && gpartType(m.name) === "button") txt = `${m.name} ${+m.value ? "pressed" : "released"} (pin ${m.drive ? "high" : "low"})`;
    else if (m.t === "part_input") txt = `${m.name} = ${fmt(m.value)}` + (m.analog !== undefined ? ` → ${m.analog} V` : m.drive !== undefined ? ` → level ${m.drive}` : ` (${m.what || "set"})`);
    else if (m.t === "supply") txt = `supply ${m.volts} V`;
    else if (m.t === "timing") txt = m.mode === "warn" ? "timing: a part that is used too early works and says so" : "timing: a part that is used too early refuses, as on the board";
    else if (m.t === "usb") txt = { plugged: "USB: a terminal has the port open", closed: "USB: a computer, no terminal", unplugged: "USB: a charger" }[m.state];
    else if (m.t === "power") { txt = "power off and on"; cls = "W"; }
    else if (m.t === "paused" || m.t === "resumed") txt = m.t;
    else if (m.t === "http" && m.kind === "route") txt = `HTTP stub: ${m.method} ${m.path} → ${m.status} ${m.body}`;
    else if (m.t === "http" && m.kind === "served") txt = `HTTP device → ${m.method} ${m.path} (${m.status})` + (m.body ? `: ${m.body}` : "");
    else if (m.t === "http") txt = m.kind === "request" ? `HTTP you → ${m.method} ${m.path}` + (m.body ? ` (${m.body})` : "") : `HTTP ${m.status} ← ${m.path}: ${m.body}`;
    else if (m.t === "update") { txt = updateText(m); if (m.state === "interrupted" || m.went_back) cls = "W"; }
    else if (m.t === "ble") txt = "BLE " + (m.kind.startsWith("user_") ? "you → " + m.kind.slice(5) : m.kind) + (m.data !== undefined ? `: ${m.data.replace(/\n$/, "")}` : m.name ? ` ${m.name}` : "");
    else if (m.t === "mqtt") txt = `MQTT ${m.client === "user" ? "you →" : m.client + " →"} ${m.topic}: ${m.payload}`;
    else if (m.t === "can") txt = `CAN ${m.dir === "rx" ? "device →" : "→ device"} ${m.id.toString(16).padStart(m.ext ? 8 : 3, "0")}` + (m.rtr ? " RTR" : " [" + m.data.map(b => b.toString(16).padStart(2, "0")).join(" ") + "]");
    else if (m.t === "lora") { txt = m.dir === "note" ? `LoRa ${m.text}` : `LoRa ${m.dir === "rx" ? "device →" : "→ device"} ${m.data} (${m.air_ms} ms on air)` + (m.lost ? `, not received: ${m.lost}` : "");
        if (m.lost || m.dir === "note") cls = "W"; }
    else if (m.t === "modbus") { txt = m.kind === "user_set" ? `Modbus you → ${m.device} ${m.table}[${m.addr}..] = ${m.values.join(" ")}`
        : m.kind === "crc" ? `Modbus bad CRC: ${m.frame}`
        : m.kind === "exception" ? `Modbus ${m.device} exception ${m.code} (function ${m.fc}` + (m.addr !== undefined ? `, addr ${m.addr})` : ")")
        : `Modbus ${m.device} ${m.kind} ${m.table}[${m.addr}]` + (m.values ? ` = ${m.values.join(" ")}` : ` × ${m.count}`);
        if (m.kind === "exception" || m.kind === "crc") cls = "W"; }
    else if (m.t === "gps") txt = m.kind === "user_move" ? `GPS you → ${m.lat ?? ""} ${m.lon ?? ""}` : `GPS ${m.kind === "rx" ? "device →" : "→ device"} ${m.text ?? ""}`;
    else if (m.t === "modem") { txt = m.kind === "user_set" ? "LTE you → " + (m.drop_flows ? "drop the open connections" : ["network", "sim", "csq"].filter(k => k in m).map(k => `${k} ${m[k]}`).join(", "))
        : m.kind === "urc" ? `LTE modem → ${m.text}` : `LTE ${m.text}`;
        if (m.kind === "note") cls = "W"; }
    else if (m.t === "note") { txt = m.text; cls = "W"; }
    else if (m.t === "error") { txt = m.error; cls = "E"; }
    else if (m.t === "end") { txt = `session ended (${m.reason})` + (m.error ? `: ${m.error}` : ""); cls = m.reason === "error" ? "E" : "W"; }
    box.insertAdjacentHTML("beforeend", `<div class="ln"><span class="t">${m.vt !== undefined ? m.vt.toFixed(2) : ""}</span><span class="${cls}">${esc(txt)}</span></div>`);
  }
  $("updateNow").textContent = S.version ? `version ${S.version} runs` : "";   // what the bootloader started last
  $("evCount").textContent = S.events.length ? String(S.events.length) : "";
  box.scrollTop = box.scrollHeight;
}

// ---------- frame ----------
let dirty = true;
function frame() {
  if (player) player.step();
  if (dirty || player?.playing || mode === "live") {
    $("clock").textContent = S.vt.toFixed(3);
    const lag = $("lag"), sp = mode === "live" ? speedNow() : null;
    if (sp === null) { lag.textContent = mode === "live" ? "speed —" : `lag ${S.lag.toFixed(2)} s`; lag.style.color = ""; }
    else {   // live: the speed now, not the total delay since the start (a slow start would show for ever)
      lag.textContent = `speed ${sp >= 0.995 ? "1.00" : sp.toFixed(2)}×`;
      lag.style.color = sp < 0.9 ? "var(--warn)" : "";
      lag.title = `Device time per wall second over the last 5 s. Under 1×: this computer cannot run the board in real time; the page and inputs still work, only slower. Behind the wall clock since the start: ${S.lag.toFixed(1)} s.`;
    }
    $("msgs").textContent = `${S.n} msgs`;
    buildBoard(); paintBoard(); buildDevices(); paintDevices(); paintSignals(); paintBattery(); renderConsole(false); renderEvents(false); syncSliders();
    if (player) $("scrub").value = Math.round(1000 * S.vt / Math.max(0.001, player.duration));
    if (!S.end) $("foot").textContent = "";
    if (S.end) { setMode(mode, "Ended"); $("foot").textContent = `ended: ${S.end.reason} · wall ${S.end.wall_s ?? "—"} s · engine CPU ${S.end.engine_cpu_s ?? "—"} s · max lag ${S.end.lag_max_s ?? "—"} s`; }
    dirty = false;
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);

const BROKEN = { power: "power off in the middle of the download", server: "the server stopped in the middle of the image", damaged: "the image arrived with one byte changed" };
function updateText(m) {   // `update` messages: what the bootloader and the flash say, not the app
  if (m.state === "offered") return `Update: version ${m.version} (${m.kb} KB) offered at ${m.path}` + (m.interrupt === "none" ? "" : `; the first download will break: ${BROKEN[m.interrupt]}`);
  if (m.state === "interrupted") return `Update: ${BROKEN[m.how]}`;
  if (m.state === "kept") return `Update: version ${m.version} marked itself valid: it stays`;
  const v = m.version ? `version ${m.version}` : "an unknown version";
  if (m.after !== "start") return `Update: no restart, ${v} goes on`;
  return `Update: ${v} runs from ${m.partition}` + (m.went_back ? ": the bootloader went back to it" : m.kept ? "" : ", not marked valid yet: the next restart goes back");
}
