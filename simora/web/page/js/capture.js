// ---------- logic analyzer (capture) ----------
const CAP = { m: null, a: 0, b: 1 };
$("capGo").onclick = () => { send({ t: "capture", seconds: +$("capLen").value }); $("capGo").disabled = true; setTimeout(() => $("capGo").disabled = false, 1500); };
$("capClose").onclick = () => $("capModal").classList.add("hidden");
$("probeGo").onclick = () => { const p = $("probePin").value.trim(); if (p) send({ t: "probe", pin: p, on: true }); };
function probeOption(p) {   // the pin picker grows as ADC inputs and DAC outputs show up
  const l = $("probeList"); if (![...l.options].some(o => o.value === p)) l.insertAdjacentHTML("beforeend", `<option value="${esc(p)}">`);
}
function fmtT(s) { const a = Math.abs(s); return a < 1e-12 ? "0" : a >= 1 ? s.toFixed(3) + " s" : a >= 1e-3 ? (s * 1e3).toFixed(3) + " ms" : (s * 1e6).toFixed(2) + " µs"; }
function capStats(m, p) {   // edges, frequency and duty over whole periods, shortest pulse
  const e = m.edges[p] || [], rise = e.filter(x => x[1] === 1).map(x => x[0]);
  let hz = null, duty = null, minp = null;
  for (let i = 1; i < e.length; i++) { const d = e[i][0] - e[i - 1][0]; if (minp === null || d < minp) minp = d; }
  if (rise.length >= 2) {
    const r0 = rise[0], r1 = rise[rise.length - 1]; hz = (rise.length - 1) / (r1 - r0);
    let hi = 0; for (let i = 0; i < e.length - 1; i++) if (e[i][1] === 1 && e[i][0] >= r0 && e[i + 1][0] <= r1) hi += e[i + 1][0] - e[i][0];
    duty = 100 * hi / (r1 - r0);
  }
  return { n: e.length, hz, duty, minp };
}
function showCapture(m) {
  CAP.m = m; CAP.a = m.t0; CAP.b = m.t1; $("capModal").classList.remove("hidden");
  const total = m.pins.reduce((s, p) => s + (m.edges[p] || []).length, 0);
  $("capInfo").textContent = `${fmtT(m.t1 - m.t0)} from ${m.t0.toFixed(3)} s · ${total} edges` + (m.truncated ? " · truncated" : "");
  CAP.volts = [...Object.entries(m.analog || {}).map(([p, v]) => ["ADC in", p, v]), ...Object.entries(m.dac || {}).map(([p, v]) => ["DAC", p, v])];
  const vrow = ([k, p, v]) => { const ys = v.map(x => x[1]); return `<tr><td>${esc(p)}</td><td>${v.length}</td><td colspan="2">${k}: ${Math.min(...ys).toFixed(3)}–${Math.max(...ys).toFixed(3)} V</td><td>last ${ys[ys.length - 1].toFixed(3)} V</td><td></td></tr>`; };
  $("capTab").innerHTML = "<tr><th>pin</th><th>edges</th><th>frequency</th><th>duty</th><th>shortest pulse</th><th></th></tr>" + CAP.volts.map(vrow).join("") + m.pins.map(p => {
    const s = capStats(m, p), note = (m.summarized || []).includes(p) ? "PWM reported as duty/period by the model, no edges" : "";
    return `<tr><td>${esc(p)}</td><td>${s.n}</td><td>${s.hz ? (s.hz >= 1000 ? (s.hz / 1000).toFixed(3) + " kHz" : s.hz.toFixed(2) + " Hz") : "—"}</td><td>${s.duty !== null ? s.duty.toFixed(1) + " %" : "—"}</td><td>${s.minp !== null ? fmtT(s.minp) : "—"}</td><td>${note}</td></tr>`;
  }).join("");
  paintCapture();
}
function paintCapture() {
  const m = CAP.m, c = $("capCanvas"); if (!m || $("capModal").classList.contains("hidden")) return;
  const dpr = devicePixelRatio || 1, r = c.getBoundingClientRect();
  c.width = Math.round(r.width * dpr); c.height = Math.round(r.height * dpr);
  const ctx = c.getContext("2d"); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const W = r.width, H = r.height, L = 70, a = CAP.a, b = CAP.b, x = t => L + (t - a) / (b - a) * (W - L - 12);
  ctx.clearRect(0, 0, W, H); ctx.font = "11px IBM Plex Mono, monospace";
  const span = b - a, step = Math.pow(10, Math.floor(Math.log10(span / 6))), st = span / step > 30 ? step * 5 : span / step > 12 ? step * 2 : step;
  ctx.strokeStyle = "#262d36"; ctx.fillStyle = "#646d7a"; ctx.lineWidth = 1;
  for (let g = Math.ceil(a / st) * st; g <= b; g += st) { const xx = Math.round(x(g)) + .5; ctx.beginPath(); ctx.moveTo(xx, 0); ctx.lineTo(xx, H - 16); ctx.stroke(); ctx.fillText(fmtT(g - m.t0), xx + 3, H - 4); }
  const vrows = CAP.volts || [], vdd = m.vdd || 3.3, rh = Math.min(110, (H - 24) / (m.pins.length + vrows.length));
  vrows.forEach(([k, p, v], i) => {   // oscilloscope rows: volts as steps, 0 to VDD
    const y0 = 8 + i * rh, top = y0 + 6, bot = y0 + rh - 12, y = vv => bot - (bot - top) * Math.max(0, Math.min(1, vv / vdd));
    ctx.fillStyle = "#949daa"; ctx.fillText(p.replace("GPIO", "IO"), 8, (top + bot) / 2 - 2); ctx.fillText(k, 8, (top + bot) / 2 + 11);
    ctx.fillStyle = "#646d7a"; ctx.fillText(vdd.toFixed(1) + " V", L - 34, top + 4); ctx.fillText("0", L - 12, bot);
    let k2 = 0, lv = v[0][1];
    while (k2 < v.length && v[k2][0] <= a) lv = v[k2++][1];
    ctx.strokeStyle = chan(p); ctx.lineWidth = 1.6; ctx.beginPath(); ctx.moveTo(x(a), y(lv));
    for (; k2 < v.length && v[k2][0] <= b; k2++) { const px = x(v[k2][0]); ctx.lineTo(px, y(lv)); lv = v[k2][1]; ctx.lineTo(px, y(lv)); }
    ctx.lineTo(x(b), y(lv)); ctx.stroke();
  });
  m.pins.forEach((p, j) => { const i = j + vrows.length;
    const y0 = 8 + i * rh, hi = y0 + 6, lo = y0 + rh - 12, e = m.edges[p] || [];
    ctx.fillStyle = "#949daa"; ctx.fillText(p.replace("GPIO", "IO"), 8, (hi + lo) / 2 + 4);
    let lv = m.start[p] ?? (e.length ? 1 - e[0][1] : 0), k = 0;
    while (k < e.length && e[k][0] < a) lv = e[k++][1];
    ctx.strokeStyle = chan(p); ctx.lineWidth = 1.4; ctx.beginPath(); ctx.moveTo(x(a), lv ? hi : lo);
    for (; k < e.length && e[k][0] <= b; k++) { const px = x(e[k][0]); ctx.lineTo(px, lv ? hi : lo); lv = e[k][1]; ctx.lineTo(px, lv ? hi : lo); }
    ctx.lineTo(x(b), lv ? hi : lo); ctx.stroke();
  });
}
(() => {
  const c = $("capCanvas"); let drag = null;
  const tAt = ev => { const r = c.getBoundingClientRect(); return CAP.a + (ev.clientX - r.left - 70) / (r.width - 82) * (CAP.b - CAP.a); };
  c.addEventListener("wheel", ev => { ev.preventDefault(); if (!CAP.m) return; const t = tAt(ev), f = ev.deltaY < 0 ? 0.8 : 1.25;
    const span = Math.min(CAP.m.t1 - CAP.m.t0, Math.max(1e-7, (CAP.b - CAP.a) * f));
    CAP.a = Math.max(CAP.m.t0, t - (t - CAP.a) * span / (CAP.b - CAP.a)); CAP.b = Math.min(CAP.m.t1, CAP.a + span); CAP.a = CAP.b - span; paintCapture(); }, { passive: false });
  c.addEventListener("mousedown", ev => { drag = { x: ev.clientX, a: CAP.a, b: CAP.b }; });
  addEventListener("mouseup", () => drag = null);
  addEventListener("mousemove", ev => { if (!drag || !CAP.m) return; const r = c.getBoundingClientRect(), dt = (ev.clientX - drag.x) / (r.width - 82) * (drag.b - drag.a);
    let a = drag.a - dt, b = drag.b - dt; if (a < CAP.m.t0) { b += CAP.m.t0 - a; a = CAP.m.t0; } if (b > CAP.m.t1) { a -= b - CAP.m.t1; b = CAP.m.t1; } CAP.a = a; CAP.b = b; paintCapture(); });
  c.addEventListener("dblclick", () => { if (CAP.m) { CAP.a = CAP.m.t0; CAP.b = CAP.m.t1; paintCapture(); } });
  addEventListener("resize", paintCapture);
})();

