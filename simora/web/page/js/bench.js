// ---------- workbench (simora app) ----------
const bench = { catalog: null, board: null, parts: [], cm: null, building: false };
function benchCatalog(m) {
  bench.catalog = m; document.body.classList.add("has-bench"); if (m.own) return benchOwn(m);
  for (const id of ["codeBtn", "railChat", "railEval", "projectBar", "buildRun"]) $(id).classList.remove("hidden");
  const ms = m.assistant_models || [];
  $("modelSel").innerHTML = ms.map(x => `<option value="${esc(x.id)}">${esc(x.label)}${x.recommended ? " (recommended)" : ""}</option>`).join("");
  if (m.assistant_model) $("modelSel").value = m.assistant_model;
  $("modelBar").classList.toggle("hidden", ms.length < 2);
  send({ t: "evals_get" });
  const fams = [...new Set(m.boards.map(b => b.family))];
  $("boardSel").innerHTML = fams.map(f => `<optgroup label="${esc(f)}">${m.boards.filter(b => b.family === f).map(b => `<option value="${esc(b.id)}">${esc(b.label)}</option>`).join("")}</optgroup>`).join("");
  bench.parts = (m.parts || []).map(p => ({ ...p }));
  if (!bench.cm && window.CodeMirror) {
    bench.cm = CodeMirror.fromTextArea($("code"), { mode: "text/x-c++src", lineNumbers: true, indentUnit: 2, tabSize: 2, matchBrackets: true });
  }
  const kept = savedProject();
  if (kept) showProject(kept); else { selectBoard(m.boards[0].id, true); setTiming(); }
  openDrawer(true);
  if (!m.assistant) { $("chatMsgs").innerHTML = '<div class="hint">The assistant needs a model. Start <span class="mono">simora app</span> with ANTHROPIC_API_KEY, MOONSHOT_API_KEY or OPENROUTER_API_KEY set; the keys stay on the server. You can still write the code under "Code and parts" and press Build &amp; run.</div>'; showTab("code"); }
  $("askText").disabled = $("askBtn").disabled = !m.assistant;
  if (kept) { showTab("code"); buildLog(`Your last project is back. "Starter project" under Examples starts over.`); }
  $("title").textContent = "Workbench"; $("subtitle").textContent = "Write the app, choose parts, Build & run (Ctrl+Enter)"; setMode("live", "Ready");
}
// `simora app --project`: the user's own project. Its code stays in the user's editor; here are its parts, its build and its run.
function benchOwn(m) {
  const o = m.own; document.body.classList.add("own");
  for (const id of ["codeBtn", "buildRun"]) $(id).classList.remove("hidden");
  $("boardSel").innerHTML = m.boards.map(b => `<option value="${esc(b.id)}">${esc(b.label)}</option>`).join("");
  $("buildRun").lastChild.textContent = o.builds ? "Build & run" : "Run";
  $("buildRun").title = (o.builds ? `${o.build}, then run it` : `Run ${o.elf}`) + " (Ctrl+Enter)";
  const kept = savedProject();
  showProject({ board: o.board, files: {}, parts: kept?.parts || [], inputs: kept?.inputs || [], timing: kept?.timing });
  $("title").textContent = o.name; $("subtitle").textContent = `${o.kind} · ${o.what}`; setMode("live", "Ready"); showTab("code");
  buildLog(o.builds ? "Write the code in your own editor. Build &amp; run builds it when a file has changed." : `Build it as you always do (${esc(o.build)}); Run takes the newest firmware.`);
}
function showTab(t) {
  for (const b of document.querySelectorAll(".tabs button[data-tab]")) b.classList.toggle("on", b.dataset.tab === t);
  showEval(false); openDrawer(true);
  $("codeBtn").classList.toggle("on", t === "code"); $("railChat").classList.toggle("on", t === "chat");
  $("tabChat").classList.toggle("hidden", t !== "chat"); $("partsEdit").classList.toggle("hidden", t !== "code"); $("editor").classList.toggle("hidden", t !== "code"); $("fileTabs").classList.toggle("hidden", t !== "code");
  if (t === "code" && bench.cm) setTimeout(() => bench.cm.refresh(), 0);
}
for (const b of document.querySelectorAll(".tabs button[data-tab]")) b.onclick = () => showTab(b.dataset.tab);
$("railChat").onclick = () => { if (!$("tabChat").classList.contains("hidden") && !document.body.classList.contains("side-closed") && $("evalView").classList.contains("hidden")) openDrawer(false); else showTab("chat"); };
$("modelSel").onchange = () => send({ t: "model", id: $("modelSel").value });
function chatMsg(m) {
  const box = $("chatMsgs"); box.querySelector(".hint")?.remove();
  const d = document.createElement("div"); d.className = "msg " + m.role; d.textContent = m.text; box.appendChild(d); box.scrollTop = box.scrollHeight;
}
function benchProject(m) {   // the assistant wrote code and parts: show them
  replacing(() => showProject(m));
}
function showProject(p) {
  selectBoard(p.board, false); setFiles(p.files || {}); bench.parts = (p.parts || []).map(q => ({ ...q })); renderPartsEdit(); wireSoon();
  if (p.t !== "project" || p.opened) setTiming(p.timing);   // the assistant's project leaves it as it is
  bench.inputs = Object.fromEntries((p.inputs || []).map(m => [inputKey(m), m]));
}
// What a part does that is used before it is ready (board.timing): kept with the project, at once in a session that runs.
function setTiming(mode) { $("timingBox").classList.remove("hidden"); $("timing").value = mode === "strict" ? "strict" : "warn"; send({ t: "timing", mode: $("timing").value }); }
$("timing").onchange = () => setTiming($("timing").value);
// The project stays in this browser: a reload brings it back (this tab's own first, else the last one saved).
const KEEP = () => bench.catalog.own ? "simora.own:" + bench.catalog.own.path : "simora.project";
const project = () => { const inputs = keptInputs(); return { board: bench.board.id, files: projectFiles(), parts: bench.parts, ...(inputs.length ? { inputs } : {}), ...($("timing").value === "strict" ? { timing: "strict" } : {}) }; };
// The sensor values, knobs and signals as they were left (simora/keptinputs.py says which): with the project, and in place when it runs again.
bench.inputs = {};
const KEEP_CHARS = 2.5e6;   // recordings of all inputs together: a message to the server holds 4 MiB
const inputPart = (m) => m.t === "part" ? m.name : m.part, inputKey = (m) => m.t === "supply" ? "supply:" : inputPart(m) + (m.input ? "." + m.input : "");
function keptInputs() {
  let room = KEEP_CHARS;
  return Object.values(bench.inputs).filter(m => m.t === "supply" || (bench.parts || []).some(q => q.name === inputPart(m)) && (room -= m.signal?.csv?.length || 0) >= 0);
}
function keepInput(m) {   // a value that moves goes to the end: "all" of a multiplexer before one of its channels
  if (m.key.endsWith(".*")) { for (const k of Object.keys(bench.inputs)) if (k.startsWith(m.key.slice(0, -1))) delete bench.inputs[k]; return; }
  delete bench.inputs[m.key]; if (m.input) bench.inputs[m.key] = m.input;
}
function savedProject() {
  for (const store of ["sessionStorage", "localStorage"]) {
    try { const p = JSON.parse(window[store].getItem(KEEP())); if (p && p.files && bench.catalog.boards.some(b => b.id === p.board)) return p; } catch { /* storage off or damaged: start fresh */ }
  }
  return null;
}
function keepProject() {
  if (!bench.board) return; const text = JSON.stringify(project()); if (text === bench.kept) return; bench.kept = text;
  for (const store of ["sessionStorage", "localStorage"]) { try { window[store].setItem(KEEP(), text); } catch { /* storage off or full */ } }
}
setInterval(() => { if (bench.catalog) keepProject(); }, 1000);
addEventListener("pagehide", () => { if (bench.catalog) keepProject(); });
function replacing(load) {   // a board, an example or the assistant puts another project in place: one step back
  const old = bench.board ? project() : null, same = (p) => JSON.stringify({ ...p, inputs: 0 }); load();
  if (!old || !old.files["src/app.cpp"].trim() || same(old) === same(project()) || bench.catalog.boards.some(b => b.template === old.files["src/app.cpp"])) return;
  buildLog('Another project is in the editor. <button class="undo" id="undoProject">Bring the previous one back</button>');
  $("undoProject").onclick = () => { showProject(old); buildLog("The previous project is back."); };
}
function ask() { const t = $("askText").value.trim(); if (!t) return; $("askText").value = ""; send({ t: "chat", text: t }); }
$("askBtn").onclick = ask;
$("askText").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); } });
// Project files: src/app.cpp and, when the app serves a page, web/ files (gzip-compressed at build time
// into include/web_assets.h, for WebServer::asset()). One editor; each file keeps its own text and history.
bench.files = { "src/app.cpp": "" }; bench.active = "src/app.cpp"; bench.docs = {};
const MODE = (f) => /\.html?$/.test(f) ? "htmlmixed" : /\.css$/.test(f) ? "css" : /\.js$/.test(f) ? "javascript" : "text/x-c++src";
function editorText() { return bench.cm ? bench.cm.getValue() : $("code").value; }
function code() { bench.files[bench.active] = editorText(); return bench.files["src/app.cpp"]; }
function projectFiles() { code(); return { ...bench.files }; }
function openFile(f) {
  bench.files[bench.active] = editorText(); bench.active = f;
  if (bench.cm) { bench.docs[f] ||= CodeMirror.Doc(bench.files[f], MODE(f)); bench.cm.swapDoc(bench.docs[f]); }
  else $("code").value = bench.files[f];
  renderFileTabs();
}
function setFiles(files) {
  bench.errAt = [];
  bench.files = { "src/app.cpp": "", ...files }; bench.docs = {}; bench.active = "src/app.cpp";
  if (bench.cm) { bench.docs["src/app.cpp"] = CodeMirror.Doc(bench.files["src/app.cpp"], MODE("src/app.cpp")); bench.cm.swapDoc(bench.docs["src/app.cpp"]); }
  else $("code").value = bench.files["src/app.cpp"];
  renderFileTabs();
}
function setCode(t) { setFiles({ "src/app.cpp": t }); }
function renderFileTabs() {
  const box = $("fileTabs"), names = Object.keys(bench.files);
  box.innerHTML = names.map(f => `<button role="tab" data-file="${esc(f)}" class="${f === bench.active ? "on" : ""}">${esc(f.replace(/^src\//, ""))}</button>`).join("")
    + (names.some(f => f.startsWith("web/")) ? "" : `<button class="add" id="addPage" title="Serve a web page from the device: web/index.html, gzip-compressed at build time">Add a web page</button>`);
  for (const b of box.querySelectorAll("[data-file]")) b.onclick = () => openFile(b.dataset.file);
  if ($("addPage")) $("addPage").onclick = () => {
    bench.files["web/index.html"] = '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n<title>Device</title></head><body>\n<h1>Hello from the device</h1>\n</body></html>\n';
    openFile("web/index.html");
    buildLog('Serve it from the app: <span class="mono">#include &lt;verino_web.h&gt;</span>, <span class="mono">#include "web_assets.h"</span>, then <span class="mono">web.asset("/", web_assets::index_html_type, web_assets::index_html, sizeof(web_assets::index_html));</span>');
  };
}
function selectBoard(id, loadTemplate) {
  bench.board = bench.catalog.boards.find(b => b.id === id); $("boardSel").value = id; $("bomCtl").classList.remove("hidden");
  if (loadTemplate) setCode(bench.board.template);
  bench.wiring = null; if (!bench.building) showTry("ready");
  if (bench.parts) { for (const q of bench.parts) if (q.pin && !benchPins().some(([v]) => v === q.pin)) delete q.pin; renderPartsEdit(); wireSoon(); }
}
const SIMPLE = { led: "LED", relay: "Relay", buzzer: "Buzzer", servo: "Servo (SG90)", fan: "Fan (PWM)", fan4: "Fan, 4-pin (PWM + tach)", button: "Button", pir: "PIR motion", pot: "Potentiometer", ldr: "LDR (light)", ntc: "NTC thermistor (10k)", motor: "DC motor + driver", stepper: "Stepper + driver", tank: "Water tank + pump", room: "Room: heater + fan", joystick: "Joystick (X, Y, switch)", encoder: "Rotary encoder", sevenseg: "7-segment digit", shift595: "74HC595 shift register", tm1637: "TM1637 4-digit display", shift165: "74HC165 + 8 switches", keypad: "Keypad (4x4 / 4x3)", sevenseg4: "4-digit 7-segment (multiplexed)", amux16: "CD74HC4067 analog mux (16)", amux8: "74HC4051 analog mux (8)" };
const MULTI = ["motor", "stepper", "tank", "room", "joystick", "encoder", "sevenseg", "fan4", "shift595", "tm1637", "shift165", "keypad", "sevenseg4", "amux16", "amux8"];   // gpioparts.MULTI: a pin per role
const DRIVERS = { motor: { tb6612: "TB6612FNG", l298n: "L298N", drv8833: "DRV8833" },   // simora/motors.py
  stepper: { a4988: "A4988 (STEP/DIR)", uln2003: "ULN2003 + 28BYJ-48" },               // simora/steppers.py
  shift595: { leds: "drives 8 LEDs", sevenseg: "drives a 7-segment digit" } };           // simora/shiftreg.py
const CHOICE_KEY = { shift595: "drives" };   // the param the picker sets (default: driver)
function benchPins() {   // header pins a part may use, from Verino's board data (taken pins left out)
  const hw = bench.board?.hw; if (!hw) return [];
  const own = bench.catalog.own, taken = new Set(own ? [] : Object.keys(hw.taken || {})), out = [];
  for (const row of Object.values(hw.header || {})) for (const e of row) {
    const s = String(e), m = s.match(/^(?:([^:]+):)?(\d+)$/);
    if (typeof e === "number" || (m && m[1])) { const n = m[2]; if (!taken.has(n)) out.push(["GPIO" + n, m[1] ? `${m[1]} · GPIO${n}` : "GPIO" + n]); }
    else if (/^(P([A-K]\d+|[01]\.\d+)|GPIO\d_IO\d\d)$/.test(s)) { if (!taken.has(s)) out.push([s, s]); }
    else if (/^[^:]+:(P([A-K]\d+|[01]\.\d+)|GPIO\d_IO\d\d)$/.test(s)) { const [l, p] = s.split(":"); if (!taken.has(p) && !out.some(([v]) => v === p)) out.push([p, `${l} · ${p}`]); }
  }
  for (const [label, n] of Object.entries(hw.labels || {})) if (!taken.has(String(n))) out.push(["GPIO" + n, `${label} · GPIO${n}`]);
  for (const p of own?.pins || []) if (!out.some(([v]) => v === p)) { const t = hw.taken?.[p] || hw.taken?.[p.replace(/^GPIO/, "")]; out.push([p, t ? `${p} (${t})` : p]); }
  return out;
}
function expanderPins(type) {   // "io.GPA0" for each expander chip in the parts whose pins take this part type
  const ex = bench.catalog.expanders; if (!ex) return [];
  return bench.parts.filter(q => ex.pins[q.model] && (ex.types[q.model] || ex.default_types).includes(type))
    .flatMap(q => ex.pins[q.model].map(n => `${q.name}.${n}`));
}
function intBox(p, i) {   // an expander's INT to a board pin (pins.h <NAME>_INT)
  const ex = bench.catalog.expanders;
  return ex && !bench.catalog.own && ex.int.includes(p.model) ? `<label class="k" title="wire its INT output to a board pin"><input type="checkbox" data-i="${i}" data-k="int" ${p.int ? "checked" : ""}> INT</label>` : "";
}
const ownI2c = () => Object.entries(bench.catalog.own?.units || {}).filter(([, l]) => l.sda && l.scl);   // the firmware's own buses (simora/pinscan.py)
const ownHand = () => bench.catalog.own?.hand;   // pairs [SDA, SCL] that look like an I2C bus which the firmware drives by hand; null: this board's emulator cannot run one
function ownBus(p, i, opt) {   // own project: a unit of the chip, a bus by hand on proposed pins, or on pins of the user's choice
  const units = ownI2c(), hand = ownHand(), at = `i2c:${p.pins?.sda}/${p.pins?.scl}`, pairs = (hand || []).map(([a, b]) => [`i2c:${a}/${b}`, `By hand · SDA ${a}, SCL ${b}`]);
  if (!hand && units.length < 2 && p.bus !== "i2c") return "";
  const cur = p.bus !== "i2c" ? p.bus || units[0]?.[0] || "" : pairs.some(([v]) => v === at) ? at : "i2c";
  return `<select data-i="${i}" data-k="bus" aria-label="I2C bus" title="By hand: the firmware switches the two pins itself (software I2C)">` + (units.length ? "" : opt("", "no I2C unit set up", cur)) +
    units.map(u => opt(u[0], ownUnit(u), cur)).join("") + pairs.map(([v, t]) => opt(v, t, cur)).join("") + opt("i2c", "By hand · pick its pins", cur) + `</select>`;
}
const NET = () => KEEP() + ":net";   // the network that the firmware looks for: in this tab only, it has a password
function netKept() { try { return JSON.parse(sessionStorage.getItem(NET())) || {}; } catch { return {}; } }
function ownNet() {
  if (!bench.catalog.own.radio) return "";
  const n = netKept(), f = (k, label, type, hint) => `<label>${label}<input type="${type}" data-net="${k}" value="${esc(n[k] ?? "")}" placeholder="${hint}" autocomplete="off"></label>`;
  return `<div class="ownnet" title="As your firmware has them: Simora's access point takes this name">${f("ssid", "Wi-Fi", "text", "simora")}${f("password", "Password", "password", "simora-pass")}${f("port", "Its web server's port", "number", "80")}</div>`;
}
const ownUnit = ([name, l]) => `${name.toUpperCase()} · SDA ${l.sda}, SCL ${l.scl}`;
function pinOptions(pins, cur, opt) {   // own project: the pins that the firmware has set up come first, with what for
  const used = bench.catalog.own?.used || {}, label = Object.fromEntries(pins), first = Object.keys(used).filter(p => label[p] && !/^(I2C|SPI|LPI2C)\d+ (?!CS)/.test(used[p]));
  if (!first.length) return pins.map(([v, t]) => opt(v, t, cur)).join("");
  return `<optgroup label="Set up by your firmware">${first.map(p => opt(p, `${p} · ${used[p]}`, cur)).join("")}</optgroup>` +
    `<optgroup label="Other pins">${pins.filter(([v]) => !first.includes(v)).map(([v, t]) => opt(v, used[v] ? `${t} (${used[v]})` : t, cur)).join("")}</optgroup>`;
}
function partKind(p) { return p.type ? "t:" + p.type : "m:" + (p.module || "generic_" + p.model); }
function renderPartsEdit() {
  const own = bench.catalog.own, mods = bench.catalog.modules || [], byId = Object.fromEntries(mods.map(m => [m.id, m]));
  const vendor = mods.filter(m => m.vendor), generic = mods.filter(m => !m.vendor);
  const opt = (v, t, cur) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(t)}</option>`;
  const kinds = (cur) => `<optgroup label="Breakout modules">${vendor.map(m => opt("m:" + m.id, m.name, cur)).join("")}</optgroup>` +
    `<optgroup label="Chips (generic breakout)">${generic.map(m => opt("m:" + m.id, m.name, cur)).join("")}</optgroup>` +
    `<optgroup label="Simple parts">${Object.entries(SIMPLE).map(([k, t]) => opt("t:" + k, t, cur)).join("")}</optgroup>`;
  const pins = benchPins();
  const wires = (p, i) => {   // own project: a pin for each connection of the part (server: connections in the wiring message)
    const names = bench.wiring?.connections?.[p.name] || [], units = Object.keys(own?.units || {}).filter(k => own.units[k].sck);
    const spi = byId[p.module || "generic_" + p.model]?.bus === "spi" && units.length > 1 ? `<select data-i="${i}" data-k="bus" aria-label="SPI bus">${units.map(u => opt(u, `${u.toUpperCase()} · SCK ${own.units[u].sck}`, p.bus || units[0])).join("")}</select>` : "";
    return spi + names.map(n => `<label class="wpin"><span>${esc(n)}</span><select data-i="${i}" data-k="pins" data-role="${esc(n)}" aria-label="Pin of ${esc(n)}">${opt("", "pick a pin", p.pins?.[n] || "")}${pinOptions(pins, p.pins?.[n] || "", opt)}</select></label>`).join("");
  };
  const third = (p, i) => {
    if (own && (MULTI.includes(p.type) || (!p.type && byId[p.module || "generic_" + p.model]?.bus !== "i2c"))) {
      const d = DRIVERS[p.type], key = CHOICE_KEY[p.type] || "driver";
      return (d ? `<select data-i="${i}" data-k="choice" aria-label="Kind">${Object.entries(d).map(([k, n]) => opt(k, n, p.params?.[key] || Object.keys(d)[0])).join("")}</select>` : "") + wires(p, i);
    }
    if (MULTI.includes(p.type) && !DRIVERS[p.type]) return `<span class="auto" title="Verino's pin solver picks a pin for each of its connections">pins auto</span>`;
    if (DRIVERS[p.type]) { const key = CHOICE_KEY[p.type] || "driver";
      return `<select data-i="${i}" data-k="choice" aria-label="${key === "driver" ? "Motor driver" : "What it drives"}" title="Pins: Verino's pin solver picks one per connection">${Object.entries(DRIVERS[p.type]).map(([k, n]) => opt(k, n, p.params?.[key] || Object.keys(DRIVERS[p.type])[0])).join("")}</select>`; }
    if (p.type) {   // a board pin, or a pin of an I/O expander in the parts (on: "io.GPA0", simora/expanders.py)
      const ex = expanderPins(p.type), cur = p.on || p.pin || "";
      return `<select data-i="${i}" data-k="pin" aria-label="Pin">${opt("", pins.length && /^GPIO/.test(pins[0][0]) && !bench.catalog.own ? "auto" : "pick a pin", cur)}${pinOptions(pins, cur, opt)}` +
        `${ex.length ? `<optgroup label="I/O expander pins">${ex.map(v => opt(v, v, cur)).join("")}</optgroup>` : ""}</select>`;
    }
    const m = byId[p.module || "generic_" + p.model];
    if (!m || m.bus !== "i2c") return `<span class="k">${m ? esc(m.bus.toUpperCase()) : ""}</span>${intBox(p, i)}`;
    const addrs = [m.address, ...Object.keys(m.address_options).map(Number)];
    const cur = p.address ?? m.address;
    const muxes = bench.parts.filter(q => q.model === "tca9548a" && q !== p).map(q => q.name);
    const muxSel = muxes.length && p.model !== "tca9548a" ? `<select data-i="${i}" data-k="mux" aria-label="Multiplexer channel" title="behind a TCA9548A: its channel">${opt("", "main bus", p.mux || "")}${muxes.flatMap(n => [...Array(8)].map((_, c) => opt(`${n}.${c}`, `${n} ch ${c}`, p.mux || ""))).join("")}</select>` : "";
    const busSel = own ? ownBus(p, i, opt) + (p.bus === "i2c" ? wires(p, i) : "") : "";
    return `<select data-i="${i}" data-k="address" aria-label="I2C address">${addrs.map(a => `<option value="${a}" ${a === cur ? "selected" : ""} title="${esc(a === m.address ? "default" : m.address_options[a])}">0x${a.toString(16).padStart(2, "0")}${a === m.address ? "" : " *"}</option>`).join("")}</select>${muxSel}${busSel}${intBox(p, i)}`;
  };
  const box = $("partsEdit");
  box.innerHTML = (bench.catalog.own ? `<div class="ownbox"><b>${esc(bench.catalog.own.name)}</b><span>${esc(bench.catalog.own.kind)} · ${esc(bench.catalog.own.what)}</span><span class="mono" title="${esc(bench.catalog.own.path)}">${esc(bench.catalog.own.path)}</span><span>${ownI2c().length ? "I2C of your firmware: " + ownI2c().map(u => esc(ownUnit(u))).join("; ") : ownHand()?.length ? `No I2C unit is set up; ${esc(ownHand()[0].join(" and "))} look like an I2C bus that your firmware drives by hand` : "Your firmware has set up no I2C bus yet"}</span>${ownNet()}</div>` : "") +
    `<div class="dh" style="display:flex;gap:8px;color:var(--muted);font-size:11.5px"><b style="color:var(--text)">Parts</b> ${own ? "as they hang on your board" : "modules on I2C, simple parts on pins"}<span style="flex:1"></span><button class="btn" id="addPart">Add part</button></div>` +
    bench.parts.map((p, i) => `<div class="prow"><input type="text" data-i="${i}" data-k="name" value="${esc(p.name)}" aria-label="Name">
      <select data-i="${i}" data-k="kind" aria-label="Part">${kinds(partKind(p))}</select><span class="pt">${third(p, i)}</span>
      <button class="x" data-del="${i}" title="Remove">✕</button></div>`).join("") +
    `<div class="wiring" id="wiring">${bench.wiring ? wiringHtml(bench.wiring) : ""}</div>`;
  for (const el of box.querySelectorAll("[data-net]")) el.onchange = () => { try { sessionStorage.setItem(NET(), JSON.stringify({ ...netKept(), [el.dataset.net]: el.value })); } catch { /* storage off */ } };
  for (const el of box.querySelectorAll("[data-k]")) el.onchange = () => {
    const i = +el.dataset.i, p = bench.parts[i], k = el.dataset.k;
    if (k === "kind") {
      const [t, v] = [el.value.slice(0, 1), el.value.slice(2)];
      const keep = { name: p.name, ...(p.set && t === "m" && byId[v]?.model === p.model ? { set: p.set } : {}) };
      bench.parts[i] = t === "t" ? { ...keep, type: v, ...(DRIVERS[v] ? { params: { [CHOICE_KEY[v] || "driver"]: Object.keys(DRIVERS[v])[0] } } : {}) } : { ...keep, module: v, model: byId[v].model, ...(byId[v].address != null ? { address: byId[v].address } : {}) };
      renderPartsEdit();
    } else if (k === "address") p.address = +el.value;
    else if (k === "choice") p.params = { ...(p.params || {}), [CHOICE_KEY[p.type] || "driver"]: el.value };
    else if (k === "pin") { delete p.pin; delete p.on; if (/^[a-z]\w*\./.test(el.value)) p.on = el.value;   /* "io.GPA0", not the nRF52840's "P0.23" */ else if (el.value) p.pin = el.value; }
    else if (k === "pins") { p.pins = { ...(p.pins || {}), [el.dataset.role]: el.value }; if (!el.value) delete p.pins[el.dataset.role]; if (p.bus === "i2c") renderPartsEdit(); }
    else if (k === "int") { if (el.checked) p.int = true; else delete p.int; }
    else if (k === "bus") {
      const [bus, at] = el.value.split(":"), was = p.bus === "i2c";
      if (bus) p.bus = bus; else delete p.bus;
      if (at) p.pins = Object.fromEntries(at.split("/").map((v, n) => [["sda", "scl"][n], v])); else if (was && bus !== "i2c") delete p.pins;
      if (was || bus === "i2c") renderPartsEdit();
    }
    else if (k === "mux") { if (el.value) p.mux = el.value; else delete p.mux; }
    else p[k] = el.value.toLowerCase().replace(/[^a-z0-9_]/g, "_");
    wireSoon();
  };
  for (const el of box.querySelectorAll("[data-del]")) el.onclick = () => { bench.parts.splice(+el.dataset.del, 1); renderPartsEdit(); wireSoon(); };
  $("addPart").onclick = () => { bench.parts.push({ name: "part" + (bench.parts.length + 1), type: "led" }); renderPartsEdit(); wireSoon(); };
}
let wireTimer = null;
function wireSoon() { clearTimeout(wireTimer); wireTimer = setTimeout(() => send({ t: "wire", board: bench.board.id, parts: bench.parts }), 250); }
function wiringHtml(w) {
  const chips = w.gpio.filter(g => !MULTI.includes(g.type)).map(g => `<span class="wchip${g.onboard ? " ob" : ""}" title="${esc(SIMPLE[g.type] || (g.type.startsWith("_m") ? (g.kind ? SIMPLE[g.kind] + " · " + g.role : "driver input") : g.type))}${g.onboard ? " on the board" : ""}"><b>${esc(g.name)}</b> ${esc(g.pin || (g.via ? `${g.via.part}.${g.via.pin}` : "?"))}</span>`).join("");
  const off = [...(w.open || []), ...(w.notes || []).filter(n => n.startsWith("not simulated"))], notes = (w.notes || []).filter(n => !off.includes(n));   // a part this board cannot run here: always in sight
  return `<div class="wl">${chips}</div>${off.map(n => `<div class="wn off">${esc(n)}</div>`).join("")}${notes.length ? `<details class="wns"${bench.notesOpen ? " open" : ""}><summary>${notes.length} wiring note${notes.length > 1 ? "s" : ""} for the real board</summary>${notes.map(n => `<div class="wn">${esc(n)}</div>`).join("")}</details>` : ""}` +
    (bench.catalog.own ? "" : `<details><summary>include/pins.h</summary><pre>${esc(w.pins_h)}</pre></details>`);
}
// parts and wiring list (S3-09b): the server builds it from the same parts; the page only saves it
document.addEventListener("toggle", (e) => { if (e.target.matches?.(".wns")) bench.notesOpen = e.target.open; }, true);
let bomWant = null;
document.querySelectorAll("[data-bom]").forEach(b => b.onclick = () => {
  if (!bench.board) return; bomWant = b.dataset.bom; send({ t: "bom", board: bench.board.id, parts: bench.parts || [] });
});
function saveText(name, text, type) {
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name;
  document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}
function benchBom(m) {
  if (bomWant === "csv") saveText("BOM.csv", m.bom_csv, "text/csv"); else saveText("WIRING.md", m.markdown, "text/markdown");
  status(`Parts list: ${m.items} items, ${m.wires} wires`); bomWant = null;
}
function benchWiring(m) {
  if (!bench.board || m.board !== bench.board.id) return;
  const was = JSON.stringify(bench.wiring?.connections || {}); bench.wiring = m; if (m.connections && JSON.stringify(m.connections) !== was) renderPartsEdit();   // now their pins can be chosen
  const el = $("wiring"); if (el) el.innerHTML = wiringHtml(m);
  $("viewSeg").classList.toggle("hidden", !bench.board.hw?.header || !Object.keys(bench.board.hw.header).length);
  if (view === "wiring") drawWiring();
}
let view = "board";
for (const b of document.querySelectorAll("#viewSeg button")) b.onclick = () => {
  view = b.dataset.v; document.querySelectorAll("#viewSeg button").forEach(x => x.classList.toggle("on", x === b));
  $("wiringView").classList.toggle("hidden", view !== "wiring"); $("boardWrap").classList.toggle("hidden", view === "wiring");
  if (view === "wiring") drawWiring();
};
const NET_COLOR = { SDA: "#45c4dc", SCL: "#9aa6f2", "3V3": "#f87171", "5V": "#fb923c", GND: "#64748b", SIG: "#34d399" };
function headerKey(e) {   // a header entry -> [key used by wires, label printed]
  const s = String(e), m = s.match(/^(?:([^:]+):)?(\d+)$/);
  if (typeof e === "number") return ["GPIO" + e, "IO" + e];
  if (m && m[1]) return ["GPIO" + m[2], m[1]];
  const st = s.match(/^([^:]+):(P(?:[A-K]\d+|[01]\.\d+)|GPIO\d_IO\d\d)$/);   // "D13:PA5", "A0:P0.03", "D4:GPIO1_IO09": a named pin printed with its header label
  if (st) return [st[2], st[1]];
  return [s, s];
}
function headerRows(hw) {   // the board's two header rows; a board known by its labels (XIAO) gets two columns
  if (hw && Object.keys(hw.header || {}).length) return { header: hw.header, schematic: false };
  if (hw?.labels && Object.keys(hw.labels).length) {
    const l = Object.entries(hw.labels).map(([k, v]) => `${k}:${v}`), half = Math.ceil(l.length / 2);
    return { header: { L: l.slice(0, half), R: [...l.slice(half), "3V3", "GND", "5V"] }, schematic: true };
  }
  return { header: null, schematic: false };
}
function drawWiring() {
  const box = $("wiringView"), w = bench.wiring, hw = bench.board?.hw;
  const { header, schematic } = headerRows(hw);
  if (!w || !header) { box.innerHTML = '<div class="empty">Add parts to see how they are wired.</div>'; return; }
  const rows = Object.entries(header), P = 17, top = 86, bx0 = 300, bw = 170;
  const sideX = [bx0, bx0 + bw];   // left header row, right header row
  const pins = [];   // {key, label, side, y}
  rows.slice(0, 2).forEach(([, list], side) => list.forEach((e, i) => { const [key, label] = headerKey(e); pins.push({ key, label, side, y: top + 24 + i * P }); }));
  let H = top + 24 + Math.max(...rows.slice(0, 2).map(([, l]) => l.length)) * P + 10, morphoY = 0;
  const conns = Object.entries(hw.morpho || {}), extra = [0, 0];
  for (const x of w.wires) {   // a pin only on the ST morpho connectors: drawn below the header, on its connector's side
    if (pins.some(q => q.key === x.board)) continue;
    conns.forEach(([conn, row], side) => {
      const i = row.findIndex(e => String(e) === x.board);
      if (i >= 0 && side < 2) {
        morphoY = morphoY || H + 14;
        pins.push({ key: x.board, label: `${conn}-${i + 1} ${x.board}`, side, y: morphoY + 10 + extra[side]++ * P });
      }
    });
  }
  if (morphoY) H = morphoY + 10 + Math.max(...extra) * P + 6;
  const gpioPin = (key) => pins.find(p => p.key === key);
  // group wires by part, pick a side: where its signal pins are
  const parts = [];
  for (const x of w.wires) { let p = parts.find(q => q.name === x.part); if (!p) parts.push(p = { name: x.part, wires: [] }); p.wires.push(x); }
  for (const p of parts) {
    const sig = p.wires.map(x => gpioPin(x.board)).filter(Boolean).filter(q => !["3V3", "5V", "GND"].includes(q.key));
    p.side = sig.length ? Math.round(sig.reduce((a, q) => a + q.side, 0) / sig.length) : 1;
    p.ty = sig.length ? sig.reduce((a, q) => a + q.y, 0) / sig.length : top + 60;
    for (const x of p.wires) {   // power: the nearest pin with that label, same side first
      const cand = pins.filter(q => q.key === x.board);
      cand.sort((a, b) => (a.side !== p.side) - (b.side !== p.side) || Math.abs(a.y - p.ty) - Math.abs(b.y - p.ty));
      x.to = cand[0];
    }
  }
  const info = Object.fromEntries([...w.bus.map(b => [b.name, (bench.catalog.modules.find(m => m.id === (b.module || "generic_" + b.model)) || {}).name || b.model]),
                                   ...w.gpio.map(g => [g.name, SIMPLE[g.type] || g.type])]);
  // stack the parts on each side in order of their wires' height
  let g = "", maxY = H;
  for (const side of [0, 1]) {
    let y = top; const list = parts.filter(p => p.side === side).sort((a, b) => a.ty - b.ty);
    for (const p of list) {
      const h = 42 + p.wires.length * 16, x0 = side ? bx0 + bw + 150 : 20, pw = 128;
      y = Math.max(y, Math.min(p.ty - h / 2, H)); p.box = { x: x0, y, w: pw, h };
      g += `<g><rect x="${x0}" y="${y}" width="${pw}" height="${h}" rx="7" fill="#161c27" stroke="#38414d"/>
        <text x="${x0 + 10}" y="${y + 17}" fill="#e4e7eb" font-family="IBM Plex Mono, monospace" font-size="11.5">${esc(p.name)}</text>
        <text x="${x0 + 10}" y="${y + 30}" fill="#949daa" font-family="IBM Plex Sans, sans-serif" font-size="9.5">${esc(String(info[p.name] || "").slice(0, 24))}</text>`;
      p.wires.forEach((x, i) => {
        const py = y + 48 + i * 16, px = side ? x0 : x0 + pw;
        x.from = { x: px, y: py };
        g += `<circle cx="${px}" cy="${py - 3}" r="3" fill="${NET_COLOR[x.net]}"/><text x="${side ? px + 8 : px - 8}" y="${py}" text-anchor="${side ? "start" : "end"}" fill="#aab6c5" font-family="IBM Plex Mono, monospace" font-size="10">${esc(x.pin)}</text>`;
      });
      g += "</g>"; y += h + 12; maxY = Math.max(maxY, y);
    }
  }
  // wires behind the boxes and the board
  let wires = "", over = "", cross = 0;
  for (const p of parts) for (const x of p.wires) {
    if (!x.to || !x.from) continue;
    const bxp = x.to.side ? sideX[1] + 8 : sideX[0] - 8, fy = x.from.y - 3, tip = `<title>${esc(p.name)}.${esc(x.pin)} → ${esc(x.to.label)} (${x.net})</title>`;
    if (x.to.side !== p.side) {   // the pin is on the far header: go over the top of the board, not behind it
      const k = ++cross, ty = top - 8 - k * 5, near = p.side ? sideX[1] + 24 + k * 5 : sideX[0] - 24 - k * 5, far = x.to.side ? sideX[1] + 18 + k * 4 : sideX[0] - 18 - k * 4;
      over += `<path class="wire" stroke="${NET_COLOR[x.net]}" stroke-dasharray="5 3" d="M${x.from.x},${fy} C${(x.from.x + near) / 2},${fy} ${near},${fy} ${near},${fy - 10} L${near},${ty + 6} Q${near},${ty} ${near + (p.side ? -6 : 6)},${ty} L${far + (x.to.side ? 6 : -6)},${ty} Q${far},${ty} ${far},${ty + 6} L${far},${x.to.y - 6} Q${far},${x.to.y} ${bxp},${x.to.y}">${tip}</path>`;
      continue;
    }
    const mid = (x.from.x + bxp) / 2;
    wires += `<path class="wire" stroke="${NET_COLOR[x.net]}" d="M${x.from.x},${fy} C${mid},${fy} ${mid},${x.to.y} ${bxp},${x.to.y}">${tip}</path>`;
  }
  wires += over;
  // the board and its two header rows
  const used = new Map(); for (const p of parts) for (const x of p.wires) if (x.to) used.set(x.to, x.net);
  let b = `<rect x="${bx0}" y="${top}" width="${bw}" height="${H - top}" rx="10" fill="#0d2a22" stroke="#1d5a4e"/>
    <text x="${bx0 + bw / 2}" y="${top + 16}" text-anchor="middle" fill="#cfe9df" font-family="IBM Plex Sans, sans-serif" font-size="11" font-weight="600">${esc(bench.board.label)}</text>`;
  if (morphoY) b += `<line x1="${bx0 + 8}" x2="${bx0 + bw - 8}" y1="${morphoY - 6}" y2="${morphoY - 6}" stroke="#1d5a4e" stroke-dasharray="3 3"/>
    <text x="${bx0 + bw / 2}" y="${morphoY + 2}" text-anchor="middle" fill="#7f9a90" font-family="IBM Plex Sans, sans-serif" font-size="9">ST morpho</text>`;
  if (schematic) b += `<text x="${bx0 + bw / 2}" y="${top + 30}" text-anchor="middle" fill="#7f9a90" font-family="IBM Plex Sans, sans-serif" font-size="9">pins by label, not by position</text>`;
  for (const q of pins) {
    const x = sideX[q.side], net = used.get(q);
    b += `<rect x="${x - 6}" y="${q.y - 6}" width="12" height="12" rx="2" fill="${net ? NET_COLOR[net] : "#0a1512"}" stroke="${net ? NET_COLOR[net] : "#3d5c52"}"/>
      <text x="${q.side ? x - 11 : x + 11}" y="${q.y + 3.5}" text-anchor="${q.side ? "end" : "start"}" fill="${net ? "#e4e7eb" : "#7f9a90"}" font-family="IBM Plex Mono, monospace" font-size="9.5">${esc(q.label)}</text>`;
  }
  const onb = w.gpio.filter(q => q.onboard).map(q => `${q.name} ${q.pin}`).join(" · ");
  // only the sides and the height in use; the whole drawing fits the panel, "Actual size" scrolls it
  const left = parts.some(p => !p.side) ? 0 : bx0 - 30 - (cross ? 24 + cross * 5 : 0), right = parts.some(p => p.side) ? bx0 + bw + 150 + 148 : bx0 + bw + 30 + (cross ? 24 + cross * 5 : 0);
  const up = Math.max(0, top - 14 - cross * 5), W = right - left, tall = maxY + 10 - up;
  box.classList.toggle("big", !!bench.wireBig);
  box.innerHTML = `<svg viewBox="${left} ${up} ${W} ${tall}" style="--w:${W}px;--h:${tall}px" aria-label="Wiring">${wires}${b}${g}</svg>
    <div class="wfoot"><button class="btn" id="wireSize">${bench.wireBig ? "Fit the panel" : "Actual size"}</button>${Object.entries(NET_COLOR).map(([n, c]) => `<span><i style="background:${c}"></i>${n === "SIG" ? "signal" : n}</span>`).join("")}${onb ? `<span style="margin-left:auto">on the board: ${esc(onb)}</span>` : ""}</div>`;
  $("wireSize").onclick = () => { bench.wireBig = !bench.wireBig; drawWiring(); };
}
function openDrawer(on) {   // the side panel: docked on wide screens, over the bench on narrow ones
  document.body.classList.toggle("side-closed", !on);
  if (!on) { $("codeBtn").classList.remove("on"); $("railChat").classList.remove("on"); }
  else { const chat = !$("tabChat").classList.contains("hidden"); $("codeBtn").classList.toggle("on", !chat); $("railChat").classList.toggle("on", chat); }
  dirty = true; if (on && bench.cm) setTimeout(() => bench.cm.refresh(), 30);
}
const sideFloats = () => matchMedia("(max-width: 1180px)").matches;
function buildLog(html) { $("buildlog").innerHTML = html; }
const STEP = { wait: "waiting for another build of this board", prepare: "preparing", compile: "compiling", link: "linking" };
function buildProgress() {   // the server sends steps and counts; the seconds run here
  const b = bench.run; if (!b || !bench.building) return;
  const n = b.compiled ? ` · ${b.compiled} files` : "", s = Math.round((performance.now() - b.t0) / 1000);
  if (!b.update) tryBar(`<span class="spin"></span><span><b>Building your app</b> · ${STEP[b.step] || "starting"}${n} · ${s} s${b.first || b.compiled > 100 ? ". The first build for a board takes a minute or two, later ones take seconds." : ""}</span>`);
  buildLog(`<span class="spin"></span>  Building for ${esc(b.board)}: ${STEP[b.step] || "starting"}${b.compiled ? ` · ${b.compiled} files` : ""} · ${Math.round((performance.now() - b.t0) / 1000)} s`
    + (b.first ? "\nThe first build for a board also compiles its framework and takes a few minutes; later ones take seconds." : ""));
}
setInterval(buildProgress, 1000);
// "src/app.cpp:18:11: error: ..." -> a button that opens the file at that line; the lines are marked in the editor
const ERR_AT = /^(?:\S*?\/)??((?:src|include|web)\/[\w./-]+):(\d+)(?::(\d+))?:/;
function clearErrors() { for (const [doc, h] of bench.errAt || []) doc.removeLineClass(h, "wrap", "errline"); bench.errAt = []; }
function goTo(file, line, col) {
  openFile(file); showTab("code"); if (!bench.cm) return;
  setTimeout(() => { const at = { line: line - 1, ch: Math.max(0, col - 1) }; bench.cm.refresh(); bench.cm.setCursor(at); bench.cm.scrollIntoView(at, 60); bench.cm.focus(); }, 30);
}
function errorLines(lines) {
  return lines.map(l => {
    const e = l.match(ERR_AT); if (!e || !(e[1] in bench.files)) return esc(l);
    if (bench.cm && / error: /.test(l)) {
      const doc = bench.docs[e[1]] ||= CodeMirror.Doc(bench.files[e[1]], MODE(e[1])), n = Math.min(+e[2], doc.lineCount()) - 1;
      bench.errAt.push([doc, doc.addLineClass(n, "wrap", "errline")]);
    }
    return `<button data-at="${esc(e[1])}:${e[2]}:${e[3] || 1}" title="Go to this line">${esc(l)}</button>`;
  }).join("\n");
}
function benchBuild(m) {
  if (m.state === "running") { clearErrors(); if (!m.update) coverageStart(); bench.building = true; bench.run = { board: m.board, update: m.update, t0: performance.now() }; $("buildRun").disabled = $("updateGo").disabled = true; buildProgress(); return; }
  if (m.state === "progress") { Object.assign(bench.run ||= { board: bench.board.id, t0: performance.now() }, m); bench.building = true; buildProgress(); return; }
  bench.building = false; $("buildRun").disabled = $("updateGo").disabled = false; if (!m.update) showTry(m.ok ? "run" : "failed");   // an update: the device and its hint go on
  if (m.own && m.used) { Object.assign(bench.catalog.own, { used: m.used, units: m.units, hand: m.hand }); renderPartsEdit(); }
  if (m.own && m.ok) { buildLog(`<span class="ok">Ready in ${m.seconds} s</span> · ${esc(m.elf)}${(m.notes || []).map(n => `<div class="wn">${esc(n)}</div>`).join("")}`); return; }
  const head = m.ok ? `<span class="ok">${m.cached ? "Ready</span> · built before, nothing to compile" : `Built in ${m.seconds} s</span> · ${m.compiled} files compiled`}${m.size?.length ? " · " + esc(m.size.join(" · ").replace(/\[=* *\]\s*/g, "").replace(/ \(used (\d+) bytes from (\d+) bytes\)/g, (_, u, n) => ` of ${Math.round(n / 1024)} KB`).replace(/:\s+/g, " ")) : ""}` : `<span class="bad">Build failed after ${m.seconds} s</span>`;
  buildLog(head + (m.ok ? "" : "\n\n" + errorLines((m.errors && m.errors.length ? m.errors : m.log_tail) || [])));
  for (const b of $("buildlog").querySelectorAll("[data-at]")) b.onclick = () => { const [f, l, c] = b.dataset.at.split(":"); goTo(f, +l, +c); };
  if (m.ok && !$("tabChat").classList.contains("hidden")) return;   // chatting: keep the drawer open
  if (m.ok && sideFloats()) setTimeout(() => openDrawer(false), 400);   // docked: the code stays in view
}
// ---------- what the running app does with its memory, under the build's own line (simora/livememory.py) ----------
function memoryLine() {
  const box = $("buildlog"), m = S.memory; if (!box || bench.building || !m || box.querySelector(".bad")) return;
  let el = $("memLine"); if (!el) { el = document.createElement("div"); el.id = "memLine"; box.append(el); }
  const low = (m.stacks || []).filter(s => s.left < 256 || !/^(IDLE|ipc|interrupts)/.test(s.stack)).slice(0, 4);
  el.innerHTML = [low.length ? "Never used of the stacks: " + low.map(s => `<span${s.left < 256 ? ' class="low"' : ""}>${esc(s.stack)} ${s.left}${s.size ? ` of ${s.size}` : ""} bytes</span>`).join(", ") : "",
    m.heap ? `heap ${(m.heap.in_use / 1024).toFixed(1)} KB in use` : ""].filter(Boolean).join(" · ");
}
// ---------- which lines of the app ran, beside their numbers, and what never did (simora/livecoverage.py) ----------
function coverageStart() {   // the lines as they go into the build: the marks stay with them while the user goes on writing
  coverageClear(); bench.cover = { lines: {}, at: 0 };
  if (!bench.cm) return;
  for (const [f, d] of Object.entries(bench.docs)) { const all = bench.cover.lines[f] = []; d.eachLine(l => { all.push([l, ""]); }); }
}
function coverageClear() {
  for (const [f, all] of Object.entries(bench.cover?.lines || {})) for (const e of all) if (e[1]) { bench.docs[f]?.removeLineClass(e[0], "gutter", e[1]); e[1] = ""; }
}
function coverageShow() {
  const box = $("buildlog"), m = S.coverage; if (!box || bench.building || !m || !bench.cover || box.querySelector(".bad")) return;
  for (const [f, of] of Object.entries(m.lines || {})) {
    const all = bench.cover.lines[f], doc = bench.docs[f]; if (!all || !doc) continue;
    for (const kind of ["ran", "never", "unsure"]) for (const n of of[kind]) {
      const e = all[n - 1], c = "cov-" + kind; if (!e || e[1] === c) continue;
      if (e[1]) doc.removeLineClass(e[0], "gutter", e[1]); doc.addLineClass(e[0], "gutter", c); e[1] = c;
    }
  }
  let el = $("covLine"); if (!el) { el = document.createElement("div"); el.id = "covLine"; box.append(el); }
  const names = m.never.map(n => n.replace(/^src\/app\.cpp: /, "")), never = bench.cover.lines["src/app.cpp"] ? m.lines?.["src/app.cpp"]?.never || [] : [];
  const html = (names.length ? `Never ran: ${names.slice(0, 6).map(n => `<span>${esc(n)}</span>`).join(", ")}${names.length > 6 ? ` and ${names.length - 6} more` : ""}` : `All ${m.functions} functions ran`)
    + (never.length ? ` · <button class="undo" id="covNext" title="Go to the next line that no input has reached yet">${never.length} line${never.length > 1 ? "s" : ""} never ran</button>` : "")
    + (m.ended !== undefined ? " · marks of the version before the update" : "")
    + (m.lines && !bench.catalog.own ? ` · <button class="undo" id="covExact" title="${m.lines_exact ? "Build again as the app is shipped" : "The compiler merges and moves lines, so some marks are missing. Without its optimiser every line is known; the app is then larger, slower and takes more stack"}">${m.lines_exact ? "Lines are exact, app not optimised: back to normal" : "Make the lines exact"}</button>` : "");
  if (el.shown === html) return; el.innerHTML = el.shown = html;
  if ($("covNext")) $("covNext").onclick = () => {
    const at = never.map(n => bench.docs["src/app.cpp"].getLineNumber(bench.cover.lines["src/app.cpp"][n - 1]?.[0])).filter(n => n !== null && n !== undefined);
    if (at.length) goTo("src/app.cpp", at[bench.cover.at++ % at.length] + 1, 1);
  };
  if ($("covExact")) $("covExact").onclick = () => { bench.exact = !m.lines_exact; $("buildRun").click(); };
}
// ---------- what to try: one line over the board ----------
function tryBar(html) { const b = $("tryBar"); b.innerHTML = html; b.classList.toggle("hidden", !html); dirty = true; }
function hintsOf(app) {   // a starter or an example is known by its first line, also after a change further down
  const first = s => s.trimStart().split("\n", 1)[0], line = first(app);
  if (!line) return [];
  const b = bench.board; if (first(b.template) === line) return b.try || [];
  return (bench.catalog.examples || []).find(e => first(e.app) === line)?.try || [];
}
let tryAt = 0, tryWait = null;
function showTry(state, k = 0) {
  clearInterval(tryWait);
  if (state === "failed") return tryBar('<span><b>The build failed.</b> The message at the bottom left opens the line.</span>');
  if (bench.catalog.own && state !== "run") return tryBar(`<span><b>${esc($("buildRun").textContent.trim())}</b> starts your firmware on a simulated ${esc(bench.board.label)}. Add the parts that hang on your board first.</span>`);
  if (state === "ready") return tryBar(`<span><b>Build &amp; run</b> starts this app on a simulated ${esc(bench.board.label)}. No hardware is needed.</span>`);
  const hints = hintsOf(code()); if (!hints.length) return tryBar("");
  tryAt = k % hints.length; const h = hints[tryAt];
  tryBar(`<span id="tryText"><b>Try it</b> ${esc(h.text)}</span><button class="btn" id="tryDo">Do it</button>${hints.length > 1 ? `<button class="btn quiet" id="tryNext" title="Another thing to try">${tryAt + 1} of ${hints.length} ›</button>` : ""}<button class="btn quiet" id="tryClose" aria-label="Hide" title="Hide">✕</button>`);
  $("tryClose").onclick = () => tryBar(""); if ($("tryNext")) $("tryNext").onclick = () => showTry("run", tryAt + 1);
  $("tryDo").onclick = () => doTry(h);
}
function deviceTime(ms) {   // resolves when the device is that much further; a busy server is slow, so at most six times as long
  const vt0 = S.vt, t0 = performance.now();
  return new Promise(done => { const w = setInterval(() => { if (S.end || (S.vt - vt0) * 1000 >= ms || performance.now() - t0 > 6 * ms) { clearInterval(w); done(); } }, 20); });
}
async function doTry(h) {   // the hint's own messages, then the proof that it worked
  $("tryDo").disabled = true; if (h.dock) showDock(h.dock);
  const u = S.uart.length, bar = $("tryText"), e0 = $("events").childElementCount;
  for (const m of h.do) if (m.wait) await deviceTime(m.wait); else if (m.t === "offer_update") offerUpdate(m.interrupt, m.edit); else send(m);
  const t0 = performance.now(), vt0 = S.vt, seen = () => h.see.serial ? S.uart.slice(u).some(m => new RegExp(h.see.serial).test(m.line))
    : h.see.event ? [...$("events").children].slice(e0).some(d => new RegExp(h.see.event).test(d.textContent)) : performance.now() - t0 > 1500;   // the device's page shows itself
  clearInterval(tryWait);
  tryWait = setInterval(() => {
    if (!bar.isConnected) return clearInterval(tryWait);
    const ok = seen(), within = h.see.within || 15;   // in the device's time: a busy server is slow, not wrong
    if (!ok && !S.end && S.vt - vt0 < within && performance.now() - t0 < within * 6000) return;
    clearInterval(tryWait); bar.querySelector("b").textContent = ok ? "✓ Done" : "No answer yet"; bar.classList.toggle("done", ok); $("tryDo").disabled = false; $("tryDo").textContent = "Again";
  }, 200);
}
$("codeBtn").onclick = () => { if (!$("partsEdit").classList.contains("hidden") && !document.body.classList.contains("side-closed") && $("evalView").classList.contains("hidden")) openDrawer(false); else showTab("code"); };
$("closeDrawer").onclick = () => openDrawer(false);
$("boardSel").onchange = (e) => replacing(() => selectBoard(e.target.value, true));
const starter = () => replacing(() => { bench.inputs = {}; bench.parts = (bench.catalog.parts || []).map(p => ({ ...p })); selectBoard(bench.board.id, true); });
function loadExample(id) {   // its code and parts on the current board (pins from the solver), or on the first board that can run it
  const ex = (bench.catalog.examples || []).find(e => e.id === id); if (!ex) return;
  const board = ex.boards.includes(bench.board.id) ? bench.board.id : ex.boards[0];
  benchProject({ board, files: { "src/app.cpp": ex.app, ...(ex.web || {}) }, parts: ex.parts });
}
function showExamples() {   // starters and examples, grouped, a sentence on each
  const b = bench.board, exs = bench.catalog.examples || [], label = id => bench.catalog.boards.find(x => x.id === id)?.label || id;
  const card = (id, name, about, other) => `<button class="excard" data-ex="${esc(id)}"><b>${esc(name)}</b><span>${esc(about)}</span>${other ? `<i>Switches to the ${esc(other)}</i>` : ""}</button>`;
  let h = `<div class="exhead"><b>Start from an example</b><button class="btn quiet" id="exClose" aria-label="Close" title="Close">✕</button></div>
    <h4>${esc(b.label)}</h4><div class="exgrid">${card("", "Starter project", "What this page opens with: a sensor, a display and the board's own parts.")}</div>`;
  for (const g of new Set(exs.map(e => e.group))) h += `<h4>${esc(g)}</h4><div class="exgrid">${exs.filter(e => e.group === g).map(e => card(e.id, e.label, e.about, e.boards.includes(b.id) ? "" : label(e.boards[0]))).join("")}</div>`;
  const d = $("examples"); d.innerHTML = h; d.showModal();
  $("exClose").onclick = () => d.close();
  for (const c of d.querySelectorAll(".excard")) c.onclick = () => { d.close(); showTab("code"); if (c.dataset.ex) loadExample(c.dataset.ex); else starter(); };
}
$("examplesBtn").onclick = showExamples;
$("examples").onclick = (e) => { if (e.target === $("examples")) $("examples").close(); };
$("saveProject").onclick = () => send({ t: "project_pack", ...project() });
$("openProject").onclick = () => $("projectFile").click();
$("projectFile").onchange = async (e) => {
  const f = e.target.files[0]; e.target.value = ""; if (!f) return;
  if (f.size > 2e6) return buildLog('<span class="bad">This file is larger than 2 MB: not a project saved from here.</span>');
  let s = ""; for (const b of new Uint8Array(await f.arrayBuffer())) s += String.fromCharCode(b);
  send({ t: "project_open", data: btoa(s) });
};
function benchZip(m) {
  saveText(m.name, Uint8Array.from(atob(m.data), c => c.charCodeAt(0)), "application/zip");
  buildLog(`Saved as ${esc(m.name)}. "Open" brings it back; its README says how to build it for the real board.`);
}
$("mqttSend").onclick = () => {
  const topic = $("mqttTopic").value.trim(); if (!topic) return;
  send({ t: "mqtt", topic, payload: $("mqttPayload").value });
};
function netBoxes(m) {   // only the boxes this session can use (live: services and served ports from hello)
  const sv = m.services || [], live = mode === "live";
  $("mqttBox").classList.toggle("hidden", !(live && sv.includes("mqtt")));
  $("stubBox").classList.toggle("hidden", !(live && sv.includes("http")));
  $("httpBox").classList.toggle("hidden", !(live && (m.served || []).length));
  const on = m.served_on || {}, port = on["80"] || Object.values(on)[0];   // the device's web page, if it serves one
  const local = ["localhost", "127.0.0.1", "[::1]", ""].includes(location.hostname);
  $("httpOpen").classList.toggle("hidden", !(live && port && local));
  if (port) $("httpOpen").href = `http://127.0.0.1:${port}/`;
  $("updateBox").classList.toggle("hidden", !(live && m.updates)); $("updateNow").textContent = "";
  $("bleBox").classList.toggle("hidden", !(live && sv.includes("ble")));
  devicePage(live && port && local ? `http://127.0.0.1:${port}/` : null);
  $("capCtl").classList.toggle("hidden", !(live && (m.watch || []).length));
  const probeable = [...new Set([...(m.watch || []), ...(m.gpio_parts || []).flatMap(g => g.pins ? Object.values(g.pins) : [g.pin])])].sort();
  $("probeList").innerHTML = ""; probeable.forEach(probeOption); if (!$("probePin").value && probeable.length) $("probePin").value = probeable[0];
  $("probeCtl").classList.toggle("hidden", !live);
  for (const k of ["can", "modbus", "gps", "modem"]) $(k + "Box").classList.toggle("hidden", !(live && sv.includes(k)));
  $("mbDevice").innerHTML = (m.modbus_devices || []).map(d => `<option>${esc(d)}</option>`).join("");
  const anyNet = [...document.querySelectorAll(".netpane .tools.net")].some(b => !b.classList.contains("hidden"));
  $("netNone").classList.toggle("hidden", anyNet); $("netDot").classList.toggle("hidden", !anyNet);
}
let pageUrl = null;
function devicePage(url) {   // the device's own web page, live in the dock while the session runs
  if (url === pageUrl) return; pageUrl = url;
  $("pageDot").classList.toggle("hidden", !url); $("pageBar").classList.toggle("hidden", !url);
  $("pageNone").classList.toggle("hidden", !!url); $("devFrame").classList.toggle("hidden", !url);
  $("pageUrl").textContent = url || "";
  if (url && dockTab === "page") $("devFrame").src = url; else if (!url) $("devFrame").removeAttribute("src");
  if (url) showDock("page");   // a new page: show it once; the other tabs stay a click away
}
$("pageReload").onclick = () => { if (pageUrl) $("devFrame").src = pageUrl; };
let dockTab = "sig";
function showDock(k) {
  dockTab = k;
  for (const b of document.querySelectorAll(".dock-tabs [data-dock]")) b.classList.toggle("on", b.dataset.dock === k);
  for (const p of document.querySelectorAll(".dock-body")) p.classList.toggle("hidden", p.dataset.pane !== k);
  $("sigEnd").classList.toggle("hidden", k !== "sig");
  if (k === "page" && pageUrl && $("devFrame").getAttribute("src") !== pageUrl) $("devFrame").src = pageUrl;
  dirty = true;
}
for (const b of document.querySelectorAll(".dock-tabs [data-dock]")) b.onclick = () => showDock(b.dataset.dock);
$("canSend").onclick = () => {
  const id = parseInt($("canId").value.trim() || "0", 16), data = $("canData").value.trim().split(/[\s,]+/).filter(Boolean).map(h => parseInt(h, 16) & 255);
  if (Number.isNaN(id) || data.some(Number.isNaN)) return;
  send({ t: "can", frame: { id, data, ext: $("canExt").checked } });
};
$("mbSet").onclick = () => {
  const values = $("mbValues").value.trim().split(/[\s,]+/).filter(Boolean).map(Number);
  if (!values.length || values.some(Number.isNaN)) return;
  send({ t: "modbus", device: $("mbDevice").value, table: $("mbTable").value, start: +$("mbStart").value || 0, values });
};
$("modemDrop").onclick = () => send({ t: "modem", drop_flows: true });
$("modemSet").onclick = () => {
  const csq = parseInt($("modemCsq").value, 10);
  send({ t: "modem", network: $("modemNet").value, sim: $("modemSim").value, ...(Number.isNaN(csq) ? {} : { csq }) });
};
$("gpsMove").onclick = () => {
  const lat = parseFloat($("gpsLat").value), lon = parseFloat($("gpsLon").value);
  if (Number.isNaN(lat) || Number.isNaN(lon)) return;
  send({ t: "gps", lat, lon });
};
$("httpSend").onclick = () => send({ t: "http", method: $("httpMethod").value, path: $("httpPath").value.trim() || "/", body: $("httpBody").value });
$("stubSet").onclick = () => send({ t: "http_route", method: "GET", path: $("stubPath").value.trim() || "/", status: +$("stubStatus").value || 200, body: $("stubBody").value });
function offerUpdate(how, edit) {   // edit: [old, new], a change in the app that a hint makes for the user
  if (bench.building) return;
  const files = projectFiles(); if (edit) files["src/app.cpp"] = files["src/app.cpp"].replace(edit[0], edit[1]);
  send({ t: "offer_update", files, parts: bench.parts, path: $("updatePath").value.trim() || "/fw.bin", interrupt: how });
}
$("updateGo").onclick = () => offerUpdate($("updateHow").value);
$("bleConnect").onclick = () => send({ t: "ble", action: "connect" });
$("bleDisconnect").onclick = () => send({ t: "ble", action: "disconnect" });
$("bleSend").onclick = () => { send({ t: "ble", action: "write", data: $("bleLine").value + "\n" }); $("bleLine").value = ""; };
$("buildRun").onclick = () => {
  if (bench.building) return;
  send({ t: "build_run", board: bench.board.id, files: projectFiles(), parts: bench.parts, inputs: keptInputs(), watch: bench.board.watch, exact: !!bench.exact, ...(bench.catalog.own ? { net: { ...netKept(), port: +netKept().port || 80 } } : {}) });
};
addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && bench.catalog) { e.preventDefault(); $("buildRun").click(); } });

