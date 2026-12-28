// ---------- helpers ----------
function setPlayIcon(on) { const i = $("playIcon"); i.dataset.on = on ? "1" : "0"; i.innerHTML = on ? '<rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/>' : '<path d="M7 5v14l12-7z"/>'; }
function setMode(kind, text) { $("scrub").classList.toggle("hidden", kind === "live"); $("speed").classList.toggle("hidden", kind === "live"); const c = $("mode"); c.className = "chip " + (text === "Ended" || text === "Disconnected" ? "ended" : kind); c.querySelector("span").textContent = text; }
function title() { const h = S.hello; if (!h) return; const b = typeof bench !== "undefined" && bench.board && h.board === "workbench-" + bench.board.id ? bench.board.label : "";
  const n = (h.parts || []).length + (h.gpio_parts || []).length;
  $("title").textContent = b || h.board || "Session"; $("subtitle").textContent = `simulated, with ${n} part${n === 1 ? "" : "s"}`;
  $("title").parentElement.title = `${(h.platform || "").replace(/^(stm32|numicro):/, "")} on ${ENGINE[h.engine] || h.engine}, in steps of ${Math.round(h.slice_s * 1000)} ms`; }
const ENGINE = { qemu: "QEMU", renode: "Renode", "esp-emu": "Espressif's emulator" };
function status(s) { $("status").textContent = s; }
function esc(s) { return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
function fmt(v) { v = +v; return Math.abs(v) >= 100 ? v.toFixed(0) : String(+v.toFixed(2)); }
function label(n) { return n.replace(/_(c|pct|hpa|pa|v|mv|a|ua|lux|ppm|g|dps)$/i, "").replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase()); }

// ---------- start ----------
addEventListener("DOMContentLoaded", async function start() {
  const q = new URLSearchParams(location.search);
  const embedded = document.getElementById("recording");
  if (embedded && embedded.textContent.trim()) { $("demo").classList.remove("hidden"); $("demo").onclick = () => loadRecording(embedded.textContent, "demo recording"); }
  if (q.get("replay")) { try { const r = await fetch(q.get("replay")); loadRecording(await r.text(), q.get("replay")); return; } catch (e) { status(`Cannot load ${q.get("replay")}`); } }
  if ((q.get("autoplay") !== null || document.body.dataset.autoplay) && embedded && embedded.textContent.trim()) {
    if (document.body.dataset.autoplay) $("connect").classList.add("hidden");   // a static copy has no server to connect to
    loadRecording(embedded.textContent, "demo recording"); return; }
  if (document.body.dataset.served || (location.protocol.startsWith("http") && q.get("live") !== null)) connectLive();
});

