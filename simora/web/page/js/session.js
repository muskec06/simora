// ---------- replay ----------
let player = null, mode = "idle", ws = null;
class Player {
  constructor(msgs) { this.msgs = msgs; this.i = 0; this.playing = false; this.speed = 1; this.t = 0; this.last = 0;
    this.duration = Math.max(0, ...msgs.filter(m => m.vt !== undefined).map(m => m.vt)); }
  play() { this.playing = true; this.last = performance.now(); setPlayIcon(true); }
  pause() { this.playing = false; setPlayIcon(false); dirty = true; }
  seek(t) { S = fresh(); boardKey = devKey = ""; this.i = 0; this.t = t; this.advance(); renderConsole(true); renderEvents(true); buildParts(); dirty = true; }
  advance() { while (this.i < this.msgs.length) { const m = this.msgs[this.i]; if (m.vt !== undefined && m.vt > this.t && m.t !== "hello") break; apply(m); this.i++; } S.vt = Math.max(S.vt, Math.min(this.t, this.duration)); }
  step() { if (!this.playing) return; const now = performance.now(); this.t += (now - this.last) / 1000 * this.speed; this.last = now; this.advance();
    if (this.i >= this.msgs.length) { this.pause(); } }
}
function loadRecording(text, name) {
  const msgs = text.split(/\r?\n/).filter(Boolean).map(l => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean);
  if (!msgs.length || msgs[0].t !== "hello") { status(`${name}: not a Simora session recording`); return; }
  closeLive(); player = new Player(msgs); mode = "replay";
  $("welcome").classList.add("hidden"); setMode("replay", "Replay");
  for (const id of ["play", "restart", "scrub"]) $(id).disabled = false; $("stop").disabled = true;
  player.seek(0); title(); player.play(); status(`Replaying ${name} · ${msgs.length} messages · ${player.duration.toFixed(1)} s`);
}

// ---------- live ----------
function connectLive(url) {
  closeLive(); player = null; S = fresh(); boardKey = devKey = ""; renderConsole(true); renderEvents(true);
  url ||= new URLSearchParams(location.search).get("ws") || `${location.protocol === "https:" ? "wss" : "ws"}://${location.host || "127.0.0.1:8765"}/`;
  status(`Connecting to ${url} …`);
  try { ws = new WebSocket(url); } catch (e) { status(`Cannot connect: ${e.message}`); return; }
  ws.onopen = () => { mode = "live"; $("welcome").classList.add("hidden"); setMode("live", "Live"); status("Connected"); $("status").title = url;
    $("restart").disabled = true; $("scrub").disabled = true; setPlayIcon(true); runButtons(); };
  ws.onmessage = (e) => { const m = JSON.parse(e.data);
    if (m.t === "catalog") { benchCatalog(m); return; }
    if (m.t === "build") { benchBuild(m); return; }
    if (m.t === "chat") { chatMsg(m); return; }
    if (m.t === "project") { benchProject(m); return; }
    if (m.t === "keep") { keepInput(m); return; }
    if (m.t === "wiring") { benchWiring(m); return; }
    if (m.t === "project_zip") { benchZip(m); return; }
    if (m.t === "bom") { benchBom(m); return; }
    if (m.t === "model") { $("modelSel").value = m.id; return; }
    if (m.t === "evals") { evalState(m); return; }
    if (m.t === "eval_progress") { evalProgress(m); return; }
    if (m.t === "hello") { if (S.hello) { S = fresh(); boardKey = devKey = ""; renderConsole(true); renderEvents(true); } $("stressBox").classList.add("hidden"); $("stressGo").disabled = false; setMode("live", "Live"); }
    if (m.t === "error" && (!S.hello || m.about === "project")) { buildLog(`<span class="bad">${esc(m.error)}</span>`); }
    if (m.t === "stress") { showStress(m); return; }
    apply(m); if (m.t === "hello") { title(); setPlayIcon(true); } if (m.t === "hello" || m.t === "end") runButtons(); if (m.t === "paused") setPlayIcon(false); if (m.t === "resumed") setPlayIcon(true); dirty = true; };
  ws.onclose = () => { if (mode === "live") { setMode("live", S.end ? "Ended" : "Disconnected"); status("Connection closed"); S.end ||= { t: "end" }; runButtons(); } };
  ws.onerror = () => status(`No Simora server at ${url}`);
}
function runButtons() { $("play").disabled = $("stop").disabled = $("power").disabled = !S.hello || !!S.end; $("stressGo").classList.toggle("hidden", mode !== "live" || !S.hello || !!S.end); if (S.end) $("stressGo").disabled = false; syncSupply(); syncUsb(); }   // live: only while a device runs
function closeLive() { if (ws) { try { ws.close(); } catch {} ws = null; } }
function send(m) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(m)); }

// ---------- controls ----------
$("play").onclick = () => {
  if (mode === "replay" && player) { if (player.playing) player.pause(); else { if (player.i >= player.msgs.length) player.seek(0); player.play(); } }
  else if (mode === "live") { const pausing = $("playIcon").dataset.on === "1"; send({ t: pausing ? "pause" : "resume" }); }
};
$("restart").onclick = () => { if (player) { player.seek(0); player.play(); } };
$("stop").onclick = () => send({ t: "stop" });
$("power").onclick = () => send({ t: "power" });
// The supply: on boards that model it. The button shows the volts and sets them back.
function syncSupply() {
  const range = S.hello?.supply, v = S.supply ?? S.hello?.vdd ?? 3.3, box = $("supply");
  $("supplyBox").classList.toggle("hidden", mode !== "live" || !range || !!S.end); if (!range) return;
  [box.min, box.max] = range; if (document.activeElement !== box || !box.dataset.drag) box.value = v;
  $("supplyBack").textContent = v.toFixed(2) + " V"; $("supplyBack").classList.toggle("off", v !== S.hello.vdd);
}
$("supply").oninput = e => { e.target.dataset.drag = "1"; $("supplyBack").textContent = (+e.target.value).toFixed(2) + " V"; };
$("supply").onchange = e => { delete e.target.dataset.drag; send({ t: "supply", volts: +e.target.value }); };
$("supplyBack").onclick = () => send({ t: "supply", volts: S.hello.vdd });
// The cable of a USB console: on a board whose console is there.
function syncUsb() { $("usbBox").classList.toggle("hidden", mode !== "live" || !S.hello?.usb || !!S.end); $("usb").value = S.usb ?? S.hello?.usb ?? "plugged"; }
$("usb").onchange = e => send({ t: "usb", state: e.target.value });
$("stressGo").onclick = () => { $("stressGo").disabled = true; send({ t: "stress" }); };
const STRESS_WORD = { ok: "Fine", silent: "Says nothing", lost: "Does not recover", hang: "Hangs", crash: "Crashes" };
const STRESS_END = { pass: "Your app takes all of it.", warning: "Your app goes on, but nothing tells the user that a part is gone.", fail: "Your app does not take all of it.", error: "The check did not finish." };
function showStress(m) {   // the robustness check (simora/stress.py): each trial as it comes, then what they mean
  const box = $("stressBox"), done = m.state === "done"; box.classList.remove("hidden");
  if (!done) { box.innerHTML = `<div class="head"><span class="spin"></span><span><b>Trying failures</b> ${esc(m.what)}</span></div>`; dirty = true; return; }
  $("stressGo").disabled = false;
  box.innerHTML = `<div class="head"><b class="${m.result}">${esc(STRESS_END[m.result] || m.result)}</b><span>${esc(m.error || "")}</span><button class="btn quiet" id="stressClose" aria-label="Close">×</button></div>` +
    (m.trials || []).map(t => `<div class="trial"><span>${esc(t.what[0].toUpperCase() + t.what.slice(1))}</span><b class="${t.result}">${STRESS_WORD[t.result] || esc(t.result)}</b><span class="why">${esc(t.text || "")}</span></div>`).join("");
  $("stressClose").onclick = () => { box.classList.add("hidden"); dirty = true; }; dirty = true;
}
$("scrub").oninput = (e) => { if (player) { const was = player.playing; player.seek(player.duration * e.target.value / 1000); if (was) player.play(); } };
for (const b of document.querySelectorAll("#speed button")) b.onclick = () => {
  document.querySelectorAll("#speed button").forEach(x => x.classList.toggle("on", x === b)); if (player) player.speed = +b.dataset.s; };
$("filter").oninput = () => renderConsole(true);
$("showBoot").onchange = () => renderConsole(true);
$("openFile").onclick = () => $("file").click();
$("file").onchange = async (e) => { const f = e.target.files[0]; if (f) loadRecording(await f.text(), f.name); };
$("connect").onclick = () => connectLive();
addEventListener("dragover", (e) => { e.preventDefault(); $("drop").classList.add("on"); });
addEventListener("dragleave", (e) => { if (e.target === $("drop")) $("drop").classList.remove("on"); });
addEventListener("drop", async (e) => { e.preventDefault(); $("drop").classList.remove("on"); const f = e.dataTransfer.files[0]; if (f) loadRecording(await f.text(), f.name); });
addEventListener("resize", () => { dirty = true; });

